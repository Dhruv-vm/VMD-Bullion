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
  isLive,
  newestCheck,
  parseTime,
  rupees,
} from "../../lib/rate-board";
import { wrap } from "./Section";

const WEIGHTS: Array<[number, string]> = [
  [1, "1 g"],
  [8, "1 sovereign"],
  [10, "10 g"],
  [50, "50 g"],
];

const goldFocus = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold";

function LiveStatus({ rates, isConnected }: { rates: BoardRate[]; isConnected: boolean }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const newest = newestCheck(rates);
  const live = isConnected && isLive(newest, now);
  return (
    <p className="flex items-center gap-2 text-sm tabular-nums text-ivory/85">
      {live ? <span className="h-2 w-2 shrink-0 rounded-full bg-gold" aria-hidden="true" /> : null}
      <span>
        {live && newest ? `Live market prices, ${exactTime(newest)}` : newest ? `Last checked ${dayAndTime(newest, now)}` : "No rates have been collected yet"}
        {isConnected ? "" : ". Reconnecting"}
      </span>
    </p>
  );
}

/** What a chosen weight costs, on the gold bar. */
function WeightCost({ rate, gst }: { rate: number; gst: number | null }) {
  const [text, setText] = useState("8");
  const grams = Number(text);
  const valid = text.trim() !== "" && Number.isFinite(grams) && grams > 0 && grams <= 100_000;
  return (
    <div className="gold-bar bg-gold px-[12%] pb-10 pt-9 text-maroon lg:px-[19%] lg:pb-14 lg:pt-28">
      <h2 className="font-display text-lg font-bold tracking-tight">How much gold?</h2>
      <div className="mt-4 grid grid-cols-[1fr_1.9fr_1fr_1fr] gap-1.5">
        {WEIGHTS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={grams === value}
            onClick={() => setText(String(value))}
            className={`min-h-11 border-2 border-maroon px-1 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-maroon ${grams === value ? "bg-maroon text-ivory" : "hover:bg-maroon/10"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <label className="mt-3 flex items-baseline justify-between gap-3 border-b-2 border-maroon pb-1">
        <span className="font-medium">Or type the grams</span>
        <input
          value={text}
          onChange={(e) => setText(e.target.value.replace(/[^\d.]/g, ""))}
          inputMode="decimal"
          maxLength={9}
          className="w-24 bg-transparent text-right text-xl font-bold tabular-nums focus:outline-none focus-visible:bg-ivory/50"
        />
      </label>
      <div className="mt-5" aria-live="polite">
        {valid ? (
          <>
            <p className="font-display text-[2rem] font-bold leading-none tracking-tight sm:text-4xl">{rupees(rate * grams)}</p>
            {gst ? <p className="mt-2 text-lg font-medium">{rupees(gst * grams)} with 3% GST</p> : null}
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
  isConnected: boolean;
  isLoading: boolean;
}

export function Hero({ rates, daily, now, isConnected, isLoading }: HeroProps) {
  const gold = findRate(rates, "MJDTA_GOLD_22K");
  const gst = findRate(rates, "MJDTA_GOLD_22K_GST");
  const published = parseTime(gold?.source_published_at);
  const day = published === null ? null : dayName(new Date(published).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now);
  const change = changeSinceDayBefore(gold, daily.MJDTA_GOLD_22K ?? []);
  const since = change ? dayName(change.date, now) : "";
  const moved = change ? Math.round(change.amount) : 0;

  return (
    <header className="overflow-hidden bg-maroon text-ivory">
      <div className={`${wrap} grid gap-x-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:pr-6`}>
        <div className="pb-10 pt-6 lg:pb-20 lg:pt-9">
          <Image src="/brand/vmd-logo-one-line-on-dark.svg" alt="VMD Bullion" width={233} height={36} priority unoptimized style={{ width: "auto" }} className={`h-8 w-auto sm:h-9 ${goldFocus}`} />
          <div className="mt-12 lg:mt-24">
            <h1 className="text-xl font-medium sm:text-2xl">
              {day === "Today" || !gold ? "Today’s 22K gold rate in Chennai" : "Latest 22K gold rate in Chennai"}
            </h1>
            {gold && published !== null ? (
              <>
                <p className="mt-3 font-display text-[3.25rem] font-bold leading-none tracking-[-0.04em] text-ivory sm:text-[5.25rem] xl:text-[6.5rem]">
                  {rupees(gold.latest_price)}
                </p>
                <p className="mt-5 text-xl font-medium sm:text-2xl">
                  for 1 gram
                  {change ? (
                    <span className="text-gold">
                      {moved === 0 ? ", the same as " : `, ${rupees(Math.abs(moved))} ${moved > 0 ? "more" : "less"} than `}
                      {since === "Yesterday" ? "yesterday" : since}
                    </span>
                  ) : null}
                </p>
                <p className="mt-4 max-w-[52ch] text-ivory/85">
                  {day === "Today"
                    ? `Set at ${clockTime(published, "Asia/Kolkata")} today by the Chennai jewellers’ association (MJDTA). Shops add making charges.`
                    : `This rate is from ${day === "Yesterday" ? "yesterday" : day}. The Chennai jewellers’ association (MJDTA) hasn’t given a new one yet. It usually does by about 10:15 am, except on Sundays.`}
                </p>
              </>
            ) : (
              <p className="mt-6 text-xl" role="status">{isLoading ? "Loading rates…" : "No rate has been collected yet."}</p>
            )}
            <div className="mt-6">{isLoading ? null : <LiveStatus rates={rates} isConnected={isConnected} />}</div>
          </div>
        </div>
        {gold ? (
          <div className="-mx-4 pb-10 sm:-mx-8 lg:mx-0 lg:pb-16">
            <WeightCost rate={gold.latest_price} gst={gst?.latest_price ?? null} />
          </div>
        ) : null}
      </div>
    </header>
  );
}
