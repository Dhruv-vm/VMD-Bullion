"use client";

import React, { useEffect, useState } from "react";
import { apiUrl } from "../../lib/api";
import { BoardRate, DailyRate, changeSinceDayBefore, clockTime, dayName, findRate, formatPrice, parseTime, weightRows } from "../../lib/rate-board";
import { Change } from "./Change";
import { band } from "./SidePanel";

const REFRESH_MS = 5 * 60_000;

type DailyRates = Record<string, DailyRate[]>;

const METALS = [
  { title: "Gold 22K", id: "MJDTA_GOLD_22K", weights: [["1 gram", 1], ["8 grams (1 pavan)", 8], ["10 grams", 10]] },
  { title: "Silver", id: "MJDTA_SILVER", weights: [["1 gram", 1], ["1 kg", 1000]] },
] satisfies Array<{ title: string; id: string; weights: Array<[string, number]> }>;

// Paise only matter on small amounts
const rupees = (value: number) => `₹${formatPrice(value, value < 1000 && !Number.isInteger(value) ? 2 : 0)}`;

/** Today's jewellery rate, worked out for the weights people buy. */
export function TodayRates({ rates }: { rates: BoardRate[] }) {
  const [daily, setDaily] = useState<DailyRates>({});
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      setNow(Date.now());
      try {
        const res = await fetch(apiUrl("/api/bullion/daily-rates"), { cache: "no-store", signal: controller.signal });
        if (res.ok) setDaily((await res.json()) as DailyRates);
      } catch {
        // The rates still show, only without the change; the next refresh tries again
      }
    };
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const gold = findRate(rates, "MJDTA_GOLD_22K");
  const published = parseTime(gold?.source_published_at);
  if (!gold || published === null) return null;

  const day = dayName(new Date(published).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now);
  const isToday = day === "Today";
  const change = changeSinceDayBefore(gold, daily.MJDTA_GOLD_22K ?? []);
  const since = change ? dayName(change.date, now) : null;
  const sinceText = since === "Yesterday" ? "yesterday" : since;

  return (
    <section aria-labelledby="today-title" className="mb-8 border-2 border-[#C9A94F]">
      <h2 id="today-title" className={`px-4 py-2.5 text-lg font-bold sm:px-6 sm:text-xl ${band}`}>
        {isToday ? "Today’s gold rate in Chennai" : "Latest gold rate in Chennai"}
      </h2>
      <div className="grid lg:grid-cols-[19rem_minmax(0,1fr)]">
        <div className="border-b border-[#CFC8B8] px-4 py-5 sm:px-6 lg:border-b-0 lg:border-r">
          <p className="text-lg font-semibold">22K gold, 1 gram</p>
          <p className="mt-1 text-6xl font-bold tabular-nums">{rupees(gold.latest_price)}</p>
          {change ? (
            <p className="mt-3 text-lg">
              <Change amount={change.amount} /> {change.amount === 0 ? "since" : "from"} {sinceText}
            </p>
          ) : null}
          <p className="mt-3 text-sm text-[#5A5548]">
            {isToday
              ? `Set at ${clockTime(published, "Asia/Kolkata")} today by the Chennai jewellers’ association (MJDTA).`
              : `This rate is from ${day === "Yesterday" ? "yesterday" : day}. The Chennai jewellers’ association (MJDTA) hasn’t given a new one yet. It usually does by about 10:15 am, except on Sundays.`}
          </p>
        </div>

        <table className="w-full self-start text-base tabular-nums sm:text-lg">
          <caption className="sr-only">Gold and silver rates by weight, before and after GST</caption>
          <thead>
            <tr className="border-b border-[#CFC8B8] text-sm text-[#5A5548] sm:text-base">
              <th scope="col" className="px-4 py-2.5 text-left font-medium sm:px-6">Weight</th>
              <th scope="col" className="px-2 py-2.5 text-right font-medium sm:px-4">Price</th>
              <th scope="col" className="px-4 py-2.5 text-right font-medium sm:px-4">With 3% GST</th>
              <th scope="col" className="hidden px-6 py-2.5 text-right font-medium sm:table-cell">{since ? `Change from ${sinceText}` : "Change"}</th>
            </tr>
          </thead>
          {METALS.map(({ title, id, weights }) => {
            const rate = findRate(rates, id);
            if (!rate) return null;
            const moved = changeSinceDayBefore(rate, daily[id] ?? []);
            return (
              <tbody key={id}>
                <tr className="bg-[#E9E6DF]">
                  <th scope="rowgroup" colSpan={4} className="px-4 py-1.5 text-left text-base font-bold sm:px-6">{title}</th>
                </tr>
                {weightRows(rate, findRate(rates, `${id}_GST`), moved?.amount ?? null, weights).map((row) => (
                  <tr key={row.label} className="border-t border-[#DDD7C9]">
                    <th scope="row" className="px-4 py-2.5 text-left font-medium sm:whitespace-nowrap sm:px-6">{row.label}</th>
                    <td className="px-2 py-2.5 text-right font-bold sm:px-4">{rupees(row.price)}</td>
                    <td className="px-4 py-2.5 text-right sm:px-4">{row.withGst === null ? "–" : rupees(row.withGst)}</td>
                    <td className="hidden px-6 py-2.5 text-right sm:table-cell">{row.change === null ? "–" : <Change amount={row.change} />}</td>
                  </tr>
                ))}
              </tbody>
            );
          })}
        </table>
      </div>
      <p className="border-t border-[#CFC8B8] px-4 py-3 text-sm text-[#5A5548] sm:px-6">
        22K (also marked 916) is the gold used for most jewellery. Shops add making charges on top of these prices.
      </p>
    </section>
  );
}
