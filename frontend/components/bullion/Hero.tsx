"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import {
  BoardRate,
  DailyRate,
  changeSinceDayBefore,
  clockTime,
  dayAndTime,
  dayName,
  exactTime,
  findRate,
  gstPercent,
  isLive,
  newestCheck,
  parseTime,
  rupees,
  whyNoRateToday,
} from "../../lib/rate-board";
import type { LiveData } from "../../lib/site";
import { BigPrice } from "./BigPrice";
import { wrap } from "./Section";
import { SECTIONS } from "./SectionNav";

const WEIGHTS: Array<[number, string]> = [
  [1, "1 g"],
  [8, "1 sovereign"],
  [10, "10 g"],
  [50, "50 g"],
];

/** Holidays aren't in a list that could go out of date: the page goes by whether a rate came. */
const WAITING = {
  early: "Today’s isn’t out yet. The Chennai jewellers’ association (MJDTA) usually sets it by about 10:15 am.",
  sunday: "The Chennai jewellers’ association (MJDTA) sets no rate on Sundays. The next one is due on Monday morning.",
  none: "The Chennai jewellers’ association (MJDTA) has set no new rate today, as happens on holidays. This page changes by itself when it does.",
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
      {live && !shut ? <span className="h-2 w-2 shrink-0 rounded-full bg-gold" aria-hidden="true" /> : null}
      <span>
        {shut ? `Markets are closed${market?.movedAt ? `. Prices last moved ${dayAndTime(market.movedAt, now)}` : ""}` : live && newest ? `Live market prices, ${exactTime(newest)}` : newest ? `Last checked ${dayAndTime(newest, now)}` : "No rates have been collected yet"}
        {isConnected ? "" : ". Reconnecting"}
      </span>
    </p>
  );
}

/** What a chosen weight costs, on the gold bar. */
function WeightCost({ rate, gst, percent }: { rate: number; gst: number | null; percent: string }) {
  const [text, setText] = useState("8");
  const grams = Number(text);
  const valid = text.trim() !== "" && Number.isFinite(grams) && grams > 0 && grams <= 100_000;
  return (
    <div className="pb-12 pt-10 lg:gold-bar lg:bg-gold lg:px-[19%] lg:pb-14 lg:pt-28 lg:text-maroon">
      <h2 className="font-display text-lg font-bold tracking-tight">How much gold?</h2>
      <div className="mt-4 grid grid-cols-[1fr_1.9fr_1fr_1fr] gap-1.5">
        {WEIGHTS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={grams === value}
            onClick={() => setText(String(value))}
            className={`min-h-12 border-2 border-gold px-1 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold lg:min-h-11 lg:border-maroon lg:focus-visible:outline-maroon ${grams === value ? "bg-gold text-maroon lg:bg-maroon lg:text-ivory" : "hover:bg-gold/15 lg:hover:bg-maroon/10"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <label className="mt-3 flex items-baseline justify-between gap-3 border-b-2 border-gold pb-1 pt-2 lg:border-maroon lg:pt-0">
        <span className="font-medium">Or type the grams</span>
        <input
          value={text}
          onChange={(e) => setText(e.target.value.replace(/[^\d.]/g, ""))}
          inputMode="decimal"
          maxLength={9}
          className="w-28 bg-transparent text-right text-xl font-bold tabular-nums focus:outline-none focus-visible:bg-gold/20 lg:focus-visible:bg-ivory/50"
        />
      </label>
      <div className="mt-5" aria-live="polite">
        {valid ? (
          <>
            <p className="font-display text-[2.75rem] font-bold leading-none tracking-tight text-gold lg:text-4xl lg:text-maroon"><BigPrice text={rupees(rate * grams)} /></p>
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
  rates: BoardRate[];
  daily: Record<string, DailyRate[]>;
  now: number;
  market: LiveData["market"];
  isConnected: boolean;
}

export function Hero({ rates, daily, now, market, isConnected }: HeroProps) {
  const gold = findRate(rates, "rate_22k");
  const gst = findRate(rates, "rate_22k_gst");
  const published = parseTime(gold?.source_published_at);
  const day = published === null ? null : dayName(new Date(published).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now);
  const change = changeSinceDayBefore(gold, daily.rate_22k ?? []);
  const since = change ? dayName(change.date, now) : "";
  const moved = change ? Math.round(change.amount) : 0;

  const isToday = day === "Today" || !gold;

  return (
    <header id={SECTIONS[0].id} className="overflow-hidden bg-maroon text-ivory">
      <div className={`${wrap} grid gap-x-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:pr-6`}>
        <div className="lg:pb-20 lg:pt-9">
          {/* On a phone the gold bar hangs from the top of the screen and holds the rate; on a computer it holds the calculator */}
          <div className="max-lg:mould max-lg:-mx-4 sm:max-lg:-mx-8">
            <div className="max-lg:gold-bar max-lg:bg-gold max-lg:px-8 max-lg:pb-14 max-lg:pt-[calc(1.75rem+env(safe-area-inset-top))] max-lg:text-center max-lg:text-maroon">
              <Image src="/brand/vmd-logo-one-line-on-gold.svg" alt="VMD Bullion" width={233} height={36} priority unoptimized style={{ width: "auto" }} className="mx-auto h-8 lg:hidden" />
              <Image src="/brand/vmd-logo-one-line-on-dark.svg" alt="VMD Bullion" width={233} height={36} priority unoptimized style={{ width: "auto" }} className="hidden h-9 lg:block" />
              <h1 className="mt-9 text-lg font-medium sm:text-2xl lg:mt-24">
                {isToday ? "Today’s 22K gold rate in Chennai" : "Latest 22K gold rate in Chennai"}
              </h1>
              {gold ? (
                <>
                  <p className="mt-3 font-display text-[clamp(3rem,16.4vw,7rem)] font-bold leading-none tracking-[-0.05em] lg:text-[5.25rem] lg:tracking-[-0.04em] xl:text-[6.5rem]">
                    <BigPrice text={rupees(gold.latest_price)} />
                  </p>
                  <p className="mt-4 text-xl font-medium sm:text-2xl lg:mt-5">
                    for 1 gram<span className="max-lg:hidden">{change ? ", " : ""}</span>
                    {change ? (
                      <span className="max-lg:mx-auto max-lg:mt-1 max-lg:block max-lg:max-w-[14ch] max-lg:font-bold max-lg:leading-snug lg:text-gold">
                        {moved === 0 ? "the same as " : `${rupees(Math.abs(moved))} ${moved > 0 ? "more" : "less"} than `}
                        {since === "Yesterday" ? "yesterday" : since}
                      </span>
                    ) : null}
                  </p>
                </>
              ) : (
                <p className="mt-6 text-xl" role="status">Today&rsquo;s rate isn&rsquo;t ready yet. Trying again by itself.</p>
              )}
            </div>
          </div>
          <div className="max-lg:mx-auto max-lg:mt-9 max-lg:max-w-md max-lg:text-center">
            {gold && published !== null ? (
              <p className="max-w-[52ch] text-ivory/85 lg:mt-4">
                {day === "Today"
                  ? `Set at ${clockTime(published, "Asia/Kolkata")} today by the Chennai jewellers’ association (MJDTA). Shops add making charges.`
                  : `This is the rate from ${day === "Yesterday" ? "yesterday" : day}. ${WAITING[whyNoRateToday(published, now) ?? "early"]}`}
              </p>
            ) : null}
            <div className="mt-4 flex max-lg:justify-center lg:mt-6">
              <LiveStatus rates={rates} market={market} isConnected={isConnected} serverNow={now} />
            </div>
          </div>
        </div>
        {gold ? (
          <div className="mt-10 border-t border-gold/40 lg:mt-0 lg:border-t-0 lg:pb-16">
            <WeightCost rate={gold.latest_price} gst={gst?.latest_price ?? null} percent={gstPercent(gold, gst)} />
          </div>
        ) : null}
      </div>
    </header>
  );
}
