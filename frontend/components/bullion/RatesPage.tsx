"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { fetchLive, fetchSite } from "../../lib/api";
import { TOO_SLOW, poll } from "../../lib/poll";
import { festivalOn } from "../../lib/festivals";
import { METALS, type Metal, applySnapshot, findRate, rupees, shareMessage, shareRate, withSilverInRupees } from "../../lib/rate-board";
import type { SiteData } from "../../lib/site";
import { BillCalculator } from "./BillCalculator";
import { FestivalStage } from "./Festival";
import { Footer } from "./Footer";
import { GrtPanel, hasGrt } from "./GrtPanel";
import { Hero } from "./Hero";
import { LiveRateBoard } from "./LiveRateBoard";
import { LoadingScreen } from "./Loader";
import { Offline } from "./Notice";
import { NewsPanel } from "./NewsPanel";
import { NextRatePanel } from "./NextRatePanel";
import { PieceMetals } from "./Piece";
import { wrap } from "./Section";
import { SectionNav } from "./SectionNav";
import { SilverCompare } from "./SilverCompare";
import { TodayRates } from "./TodayRates";

/** The server says how often to ask, going by how busy it is. A page left alone asks less, and so does one while the market is shut. */
const LIVE_SECONDS = 10;
const LEFT_OPEN_AFTER = 3 * 60_000;
const FORGOTTEN_AFTER = 15 * 60_000;
const SHUT_MS = 2 * 60_000;
const FORGOTTEN_MS = 5 * 60_000;
const SITE_MS = 5 * 60_000;
/** A phone can keep a page asleep for days. After this long without the rates, the old ones are covered until new ones come. */
const OLD_AFTER = 15 * 60_000;
/** And after this long the page is opened afresh, with any new version of the site. */
const REOPEN_AFTER = 6 * 60 * 60_000;
/** One missed check is normal on a phone; two in a row are worth saying. */
const MISSES_SHOWN = 2;

/** A page can arrive ready-made and some minutes old. Then it asks for the newest prices at once. */
const isJustMade = (site: SiteData) => Math.abs(Date.now() - site.at) < 30_000;

export function RatesPage({ initial, initialMetal }: { initial: SiteData; initialMetal: Metal }) {
  const [chosen, setChosen] = useState(initialMetal);
  const [site, setSite] = useState(initial);
  const [misses, setMisses] = useState(initial.ok ? 0 : MISSES_SHOWN);
  const [isOffline, setIsOffline] = useState(false);
  // Going by this device's clock, how long ago the shown data came. The clock may be wrong, but not by how much time passes
  const [age, setAge] = useState(0);
  const [isOld, setIsOld] = useState(false);
  const [siteMisses, setSiteMisses] = useState(0);
  const came = useRef({ any: 0, rates: 0 });

  useEffect(() => {
    came.current = { any: Date.now(), rates: Date.now() };
    const look = () => {
      if (document.hidden) return;
      const old = Date.now() - came.current.rates;
      if (old > REOPEN_AFTER) return location.reload();
      setAge(Math.max(0, Date.now() - came.current.any));
      setIsOld(old > OLD_AFTER);
    };
    const events = [[document, "visibilitychange"], [window, "pageshow"], [window, "focus"]] as const;
    for (const [target, event] of events) target.addEventListener(event, look);
    const timer = setInterval(look, 15_000);
    return () => {
      clearInterval(timer);
      for (const [target, event] of events) target.removeEventListener(event, look);
    };
  }, []);

  useEffect(() => {
    const lost = () => setIsOffline(true);
    window.addEventListener("offline", lost);
    return () => window.removeEventListener("offline", lost);
  }, []);

  // A reload keeps the metal that was chosen. The script in Loader.tsx has already worked it out for the opening.
  useEffect(() => {
    const root = document.documentElement.classList;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the server can't know this, so the first render can't have it
    if (root.contains("again")) setChosen(root.contains("opens-silver") ? "silver" : "gold");
  }, []);
  const setMetal = (metal: Metal) => {
    setChosen(metal);
    try {
      sessionStorage.setItem("vmdMetal", metal);
    } catch {
      // Private browsing in some apps has no storage. The switch still works, only a reload forgets it.
    }
  };

  // The moving prices
  useEffect(
    () => {
      let touched = Date.now();
      let unreachable = 0;
      let isShut = initial.market?.open === false;
      let every = (initial.every ?? LIVE_SECONDS) * 1000;
      const touch = () => { touched = Date.now(); };
      const wait = () => {
        const alone = Date.now() - touched;
        if (alone > FORGOTTEN_AFTER) return FORGOTTEN_MS;
        if (isShut) return SHUT_MS;
        return alone > LEFT_OPEN_AFTER ? every * 2 : every;
      };
      for (const event of ["pointerdown", "scroll", "keydown"]) window.addEventListener(event, touch, { passive: true });
      const stop = poll(async (signal) => {
        try {
          const live = await fetchLive(signal);
          unreachable = 0;
          came.current.any = Date.now();
          setAge(0);
          // An answer that was already on its way when the internet went must not bring the rates back
          if (navigator.onLine) setIsOffline(false);
          if (live.rates.length > 0) setSite((shown) => ({ ...shown, at: live.at, ok: live.ok, market: live.market, rates: applySnapshot(shown.rates, live.rates) }));
          isShut = live.market?.open === false;
          every = (live.every ?? LIVE_SECONDS) * 1000;
          setMisses((n) => (live.ok ? 0 : n + 1));
          return live.ok;
        } catch (error) {
          if (signal.aborted && signal.reason !== TOO_SLOW) return false;
          setMisses((n) => n + 1);
          // A TypeError means nothing answered at all, as on Wi-Fi without internet. An answer with an error is our side.
          unreachable = error instanceof TypeError ? unreachable + 1 : 0;
          if (unreachable >= MISSES_SHOWN) setIsOffline(true);
          return false;
        }
      }, wait, { startLater: initial.ok && isJustMade(initial) });
      return () => {
        stop();
        for (const event of ["pointerdown", "scroll", "keydown"]) window.removeEventListener(event, touch);
      };
    },
    [initial]
  );

  // Everything else every few minutes, or sooner while a part is still missing
  useEffect(
    () =>
      poll(async (signal) => {
        const fresh = await fetchSite(signal).catch((error) => {
          if (!signal.aborted || signal.reason === TOO_SLOW) setSiteMisses((n) => n + 1);
          throw error;
        });
        came.current = { any: Date.now(), rates: Date.now() };
        setAge(0);
        setIsOld(false);
        setSiteMisses(0);
        setSite((shown) => ({
          ...fresh,
          rates: fresh.rates.length > 0 ? applySnapshot(shown.rates, fresh.rates) : shown.rates,
          daily: Object.values(fresh.daily).some((d) => d.length > 0) ? fresh.daily : shown.daily,
          grt: fresh.grt ?? shown.grt,
          next: fresh.next ?? shown.next,
          news: fresh.news ?? shown.news,
        }));
        return Boolean(fresh.next && fresh.news);
      }, SITE_MS, { startLater: Boolean(initial.next && initial.news && isJustMade(initial)) }),
    [initial]
  );

  useEffect(() => {
    if (process.env.NODE_ENV === "production") navigator.serviceWorker?.register("/sw.js").catch(() => {});
  }, []);

  const all = useMemo(() => withSilverInRupees(site.rates), [site.rates]);

  // The phone's own bar above the page, and the other metal's logos, so that they are there before the switch is tapped
  useEffect(() => {
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", chosen === "silver" ? "#13263f" : "#5e0f2b");
    for (const logo of chosen === "silver" ? ["gold", "dark"] : ["silver", "dark-silver"]) new Image().src = `/brand/vmd-logo-one-line-on-${logo}.svg`;
  }, [chosen]);

  if (isOffline) return <Offline />;

  const failed = misses >= MISSES_SHOWN;
  const { rates, daily } = site;
  const at = site.at + age;
  // Silver only while there is a silver rate to show
  const metal = findRate(rates, METALS[chosen].id) ? chosen : "gold";
  const { id, name } = METALS[metal];
  const rate = findRate(rates, id);
  const rateText = rate ? rupees(rate.latest_price) : null;
  const festival = festivalOn(at);
  const share = shareRate(rates, metal);
  return (
    <div data-metal={metal} className="flex flex-1 flex-col text-ink">
      {/* Never an old rate under the word "today". If the new one can't be fetched either, the page says which day it is from */}
      {isOld && siteMisses === 0 ? <LoadingScreen /> : null}
      <PieceMetals />
      <Hero metal={metal} onMetal={setMetal} festival={festival} rates={rates} daily={daily} now={at} market={site.market} isConnected={!failed} />
      <SectionNav metal={metal} rateText={rateText} />
      {festival ? <FestivalStage festival={festival} /> : null}
      <main className="lg:bg-ivory lg:bar-pattern-ivory lg:py-6">
        {failed ? (
          <p role="alert" className="bg-true-gold">
            <span className={`${wrap} block py-3`}>New prices aren&rsquo;t coming through, so these may be old. Trying again by itself.</span>
          </p>
        ) : null}
        <div className={`${wrap} py-14 lg:py-3`}><TodayRates metal={metal} rates={rates} daily={daily} now={at} /></div>
        <div id="live" className={`${wrap} scroll-mt-6 pb-14 lg:scroll-mt-16 lg:py-3`}><LiveRateBoard metal={metal} rates={all} now={at} shops={hasGrt(site.grt, metal) ? <GrtPanel metal={metal} grt={site.grt} now={at} /> : null} /></div>
        <div id="next" className="max-lg:bg-ivory max-lg:bar-pattern-ivory lg:scroll-mt-16"><div className={`${wrap} py-14 lg:py-3`}>{metal === "gold" ? <NextRatePanel data={site.next} now={at} /> : <SilverCompare rates={all} />}</div></div>
        <div id="news" className={`${wrap} py-14 lg:scroll-mt-16 lg:py-3`}><NewsPanel metal={metal} news={site.news} now={at} /></div>
        {rate ? <div id="bill" className="max-lg:bg-ivory max-lg:bar-pattern-ivory lg:scroll-mt-16"><div className={`${wrap} py-14 lg:py-3`}><BillCalculator metal={metal} onMetal={findRate(rates, METALS.silver.id) ? setMetal : null} rate={rate.latest_price} published={rate.source_published_at} now={at} gst={findRate(rates, `${id}_gst`)?.latest_price ?? null} /></div></div> : null}
      </main>
      <Footer metal={metal} rateText={rateText && `${name} is ${rateText} a gram`} share={share ? shareMessage(share, at, festival?.wish, metal) : null} />
    </div>
  );
}
