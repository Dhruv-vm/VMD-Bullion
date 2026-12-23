"use client";

import React, { useEffect, useState } from "react";
import { fetchLive, fetchSite } from "../../lib/api";
import { poll } from "../../lib/poll";
import { applySnapshot, findRate, rupees, shareLink } from "../../lib/rate-board";
import type { SiteData } from "../../lib/site";
import { Footer } from "./Footer";
import { GrtPanel } from "./GrtPanel";
import { Hero } from "./Hero";
import { LiveRateBoard } from "./LiveRateBoard";
import { NewsPanel } from "./NewsPanel";
import { NextRatePanel } from "./NextRatePanel";
import { wrap } from "./Section";
import { SectionNav } from "./SectionNav";
import { TodayRates } from "./TodayRates";

const LIVE_MS = 5_000;
const SITE_MS = 60_000;
/** One missed check is normal on a phone; two in a row are worth saying. */
const MISSES_SHOWN = 2;

export function RatesPage({ initial }: { initial: SiteData }) {
  const [site, setSite] = useState(initial);
  const [misses, setMisses] = useState(initial.ok ? 0 : MISSES_SHOWN);

  // Prices every 5 seconds. A hidden tab doesn't ask.
  useEffect(
    () =>
      poll(async (signal) => {
        if (document.hidden) return true;
        try {
          const live = await fetchLive(signal);
          if (live.rates.length > 0) setSite((shown) => ({ ...shown, at: live.at, ok: live.ok, rates: applySnapshot(shown.rates, live.rates) }));
          setMisses((n) => (live.ok ? 0 : n + 1));
          return live.ok;
        } catch {
          if (!signal.aborted) setMisses((n) => n + 1);
          return false;
        }
      }, LIVE_MS),
    []
  );

  // Everything else every minute, or again in 5 seconds while a part is still missing
  useEffect(
    () =>
      poll(async (signal) => {
        if (document.hidden) return true;
        const fresh = await fetchSite(signal);
        setSite((shown) => ({
          ...fresh,
          rates: fresh.rates.length > 0 ? applySnapshot(shown.rates, fresh.rates) : shown.rates,
          daily: Object.values(fresh.daily).some((d) => d.length > 0) ? fresh.daily : shown.daily,
          grt: fresh.grt ?? shown.grt,
          next: fresh.next ?? shown.next,
          news: fresh.news ?? shown.news,
        }));
        return Boolean(fresh.next && fresh.news);
      }, SITE_MS),
    []
  );

  const failed = misses >= MISSES_SHOWN;
  const { rates, daily, at } = site;
  const gold = findRate(rates, "rate_22k");
  return (
    <>
      <Hero rates={rates} daily={daily} now={at} isConnected={!failed} />
      <SectionNav rateText={gold ? rupees(gold.latest_price) : null} />
      <main>
        {failed ? (
          <p role="alert" className="bg-gold">
            <span className={`${wrap} block py-3`}>New prices aren&rsquo;t coming through, so these may be old. Trying again by itself.</span>
          </p>
        ) : null}
        <div className={`${wrap} py-14 lg:py-20`}><TodayRates rates={rates} daily={daily} now={at} /></div>
        <div id="live" className={`${wrap} scroll-mt-6 pb-14 lg:scroll-mt-24 lg:pb-20`}><LiveRateBoard rates={rates} now={at} aside={<GrtPanel grt={site.grt} now={at} />} /></div>
        <div id="next" className="bg-ivory lg:scroll-mt-10"><div className={`${wrap} py-14 lg:py-20`}><NextRatePanel data={site.next} now={at} /></div></div>
        <div id="news" className={`${wrap} py-14 lg:scroll-mt-10 lg:py-20`}><NewsPanel news={site.news} now={at} /></div>
      </main>
      <Footer rateText={gold ? rupees(gold.latest_price) : null} shareHref={gold ? shareLink(rates) : null} />
    </>
  );
}
