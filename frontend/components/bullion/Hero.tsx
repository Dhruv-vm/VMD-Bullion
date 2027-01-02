"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import {
  BoardRate,
  DailyRate,
  METALS,
  Metal,
  changeSinceDayBefore,
  clockTime,
  dayAndTime,
  dayName,
  exactTime,
  findRate,
  gstPercent,
  isLive,
  newestCheck,
  oldRateNote,
  parseTime,
  rupees,
} from "../../lib/rate-board";
import type { LiveData } from "../../lib/site";
import type { Festival } from "../../lib/festivals";
import { BigPrice } from "./BigPrice";
import { Change } from "./Change";
import { FestivalStrip } from "./Festival";
import { Mark } from "./Mark";
import { MetalSwitch } from "./MetalSwitch";
import { wrap } from "./Section";
import { SECTIONS } from "./SectionNav";
import { useShrinkingBar } from "./useShrinkingBar";

const WEIGHTS: Record<Metal, { columns: string; options: Array<[number, string]> }> = {
  gold: { columns: "grid-cols-[1fr_1.9fr_1fr_1fr]", options: [[1, "1 g"], [8, "1 sovereign"], [10, "10 g"], [50, "50 g"]] },
  silver: { columns: "grid-cols-4", options: [[10, "10 g"], [100, "100 g"], [500, "500 g"], [1000, "1 kg"]] },
};

function LiveStatus({ rates, market, isConnected, serverNow }: Pick<HeroProps, "rates" | "market" | "isConnected"> & { serverNow: number }) {
  const [now, setNow] = useState(serverNow);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const newest = newestCheck(rates);
  const live = isConnected && isLive(newest, now);
  const shut = live && market?.open === false;
  return (
    <p className="flex items-center gap-2 text-sm tabular-nums text-ivory/85">
      {live && !shut ? <span className="h-2 w-2 shrink-0 rounded-full bg-metal" aria-hidden="true" /> : null}
      <span>
        {shut ? `Markets are closed${market?.movedAt ? `. Prices last moved ${dayAndTime(market.movedAt, now)}` : ""}` : live && newest ? `Live market prices, ${exactTime(newest)}` : newest ? `Last checked ${dayAndTime(newest, now)}` : "No rates have been collected yet"}
        {isConnected ? "" : ". Reconnecting"}
      </span>
    </p>
  );
}

/** What a chosen weight costs, on the bar. Each metal keeps its own weight. */
function WeightCost({ metal, rate, gst, percent }: { metal: Metal; rate: number; gst: number | null; percent: string }) {
  const [texts, setTexts] = useState({ gold: "8", silver: "100" });
  const text = texts[metal];
  const setText = (typed: string) => setTexts((old) => ({ ...old, [metal]: typed }));
  const grams = Number(text);
  const valid = text.trim() !== "" && Number.isFinite(grams) && grams > 0 && grams <= 100_000;
  return (
    <div className="pb-12 pt-10 lg:gold-bar lg:poured lg:px-[19%] lg:pb-14 lg:pt-28 lg:text-maroon">
      <h2 className="font-display text-lg font-bold tracking-tight">How much {metal}?</h2>
      <div className={`mt-4 grid gap-1.5 ${WEIGHTS[metal].columns}`}>
        {WEIGHTS[metal].options.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={grams === value}
            onClick={() => setText(String(value))}
            className={`min-h-12 border-2 border-metal px-1 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-metal lg:min-h-11 lg:border-maroon lg:focus-visible:outline-maroon ${grams === value ? "bg-metal text-maroon lg:bg-maroon lg:text-ivory" : "hover:bg-metal/15 lg:hover:bg-maroon/10"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <label className="mt-3 flex items-baseline min-h-11 cursor-text justify-between gap-3 border-b-2 border-metal pb-1 pt-2 lg:border-maroon">
        <span className="font-medium">Or type the grams</span>
        <input
          value={text}
          onChange={(e) => setText(e.target.value.replace(/[^\d.]/g, ""))}
          inputMode="decimal"
          maxLength={9}
          className="w-28 bg-transparent text-right text-xl font-bold tabular-nums focus:outline-none focus-visible:bg-metal/20 lg:focus-visible:bg-ivory/50"
        />
      </label>
      <div className="mt-5" aria-live="polite">
        {valid ? (
          <>
            <p className="font-display text-[2.75rem] font-bold leading-none tracking-tight text-metal lg:text-4xl lg:text-maroon"><BigPrice text={rupees(rate * grams)} /></p>
            {gst ? <p className="mt-2 text-lg font-medium">{rupees(gst * grams)} with {percent} GST</p> : null}
          </>
        ) : (
          <p className="text-lg font-medium">Type a weight above 0 grams.</p>
        )}
      </div>
    </div>
  );
}

interface HeroProps {
  metal: Metal;
  onMetal: (metal: Metal) => void;
  festival: Festival | null;
  rates: BoardRate[];
  daily: Record<string, DailyRate[]>;
  now: number;
  market: LiveData["market"];
  isConnected: boolean;
}

export function Hero({ metal, onMetal, festival, rates, daily, now, market, isConnected }: HeroProps) {
  const { holder, price } = useShrinkingBar();
  const { id } = METALS[metal];
  const rate = findRate(rates, id);
  const gst = findRate(rates, `${id}_gst`);
  const published = parseTime(rate?.source_published_at);
  const day = published === null ? null : dayName(new Date(published).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now);
  const change = changeSinceDayBefore(rate, daily[id] ?? []);
  const since = change ? dayName(change.date, now) : "";
  const moved = change ? Math.round(change.amount * 100) / 100 : 0;

  const isToday = day === "Today" || !rate;
  const name = metal === "gold" ? "22K gold" : "silver";

  return (
    <header id={SECTIONS[0].id} className="overflow-hidden bg-maroon recolor bar-pattern-soft text-ivory">
      <div className={`${wrap} grid gap-x-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:pr-6`}>
        <div className="relative lg:pb-20 lg:pt-9">
          {/* On a phone the gold bar hangs from the top of the screen and holds the rate; on a computer it holds the calculator */}
          <div ref={holder} className="max-lg:-mx-4 sm:max-lg:-mx-8">
          <div className="max-lg:mould">
            <div className="max-lg:gold-bar max-lg:poured max-lg:px-8 max-lg:pb-14 max-lg:pt-[calc(1.75rem+env(safe-area-inset-top))] max-lg:text-center max-lg:text-maroon">
              <Image src={`/brand/vmd-logo-one-line-on-${metal}.svg`} alt="VMD Bullion" width={233} height={36} priority unoptimized style={{ width: "auto" }} className="bar-logo mx-auto h-8 lg:hidden" />
              <Image src={`/brand/vmd-logo-one-line-on-dark${metal === "silver" ? "-silver" : ""}.svg`} alt="VMD Bullion" width={233} height={36} priority unoptimized style={{ width: "auto" }} className="hidden h-9 lg:block" />
              <h1 className="bar-title mt-9 text-lg font-medium sm:text-2xl lg:mt-24">
                {isToday ? "Today’s" : "Latest"} {name} rate
              </h1>
              {rate ? (
                <>
                  <p id="big-rate" ref={price} className="bar-price mt-3 font-display text-[clamp(3rem,16.4vw,7rem)] font-bold leading-none tracking-[-0.05em] lg:text-[5.25rem] lg:tracking-[-0.04em] xl:text-[6.5rem]">
                    <BigPrice text={rupees(rate.latest_price)} />
                  </p>
                  <p className="bar-words mt-4 text-xl font-medium sm:text-2xl lg:mt-5">
                    for 1 gram<span className="max-lg:hidden">{change ? ", " : ""}</span>
                    {change ? (
                      <span className="max-lg:mx-auto max-lg:mt-1 max-lg:block max-lg:max-w-[14ch] max-lg:font-bold max-lg:leading-snug lg:text-metal">
                        {moved === 0 ? "the same as " : `${rupees(Math.abs(moved))} ${moved > 0 ? "more" : "less"} than `}
                        {since === "Yesterday" ? "yesterday" : since}
                      </span>
                    ) : null}
                  </p>
                </>
              ) : (
                <p className="mt-6 text-xl" role="status">Today&rsquo;s rate isn&rsquo;t ready yet. Trying again by itself.</p>
              )}
              {/* What the small bar has on either side of the rate: the logo, and what the rate is. The big one has said it already, so it isn't read out twice */}
              {rate ? (
                <div aria-hidden="true" className="bar-sides hidden text-[0.8125rem] font-semibold leading-tight">
                  <Mark className="h-[1.875rem]" />
                  <div className="text-right">
                    {change ? <p className="text-sm"><Change amount={moved} plain /></p> : null}
                    <p className="whitespace-nowrap">{METALS[metal].short} {isToday ? "today" : "latest"}</p>
                  </div>
                </div>
              ) : null}
              <a href="#today" tabIndex={-1} aria-hidden="true" className="bar-up hidden" />
            </div>
          </div>
          </div>
          {findRate(rates, METALS.silver.id) ? (
            <div className="max-lg:mt-6 max-lg:text-center lg:absolute lg:right-0 lg:top-7"><MetalSwitch metal={metal} onChange={onMetal} /></div>
          ) : null}
          <div className="max-lg:mx-auto max-lg:mt-9 max-lg:max-w-md max-lg:text-center">
            {rate && published !== null ? (
              <p className="max-w-[52ch] text-ivory/85 lg:mt-4">
                {/* Holidays aren't in a list that could go out of date: the page goes by whether a rate came */}
                {oldRateNote(published, now, parseTime(rate.checked_at), festival?.name ?? null) ?? `Set at ${clockTime(published, "Asia/Kolkata")} today. Shops add making charges.`}
              </p>
            ) : null}
            <div className="mt-4 flex max-lg:justify-center lg:mt-6">
              <LiveStatus rates={rates} market={market} isConnected={isConnected} serverNow={now} />
            </div>
          </div>
          {/* After everything about the rate, and in place of the line before the weights */}
          {festival ? <FestivalStrip festival={festival} /> : null}
        </div>
        {rate ? (
          <div className={`${festival ? "" : "mt-10 border-t border-metal/40"} lg:mt-0 lg:border-t-0 lg:pb-16`}>
            <WeightCost metal={metal} rate={rate.latest_price} gst={gst?.latest_price ?? null} percent={gstPercent(rate, gst)} />
          </div>
        ) : null}
      </div>
    </header>
  );
}
