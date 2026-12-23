"use client";

import React, { useEffect, useState } from "react";
import { apiUrl } from "../../lib/api";
import { dayAndTime, dayName, formatPrice, parseTime } from "../../lib/rate-board";
import { Change } from "./Change";
import { band } from "./SidePanel";

interface TestRecord {
  tests: number;
  average_error: number;
  average_error_if_unchanged: number;
  direction_right: number;
  direction_tests: number;
}

interface NextRate {
  status: "EXPERIMENTAL" | "COLLECTING" | "WORLD_PRICE_TOO_OLD";
  training_rows: number;
  required_rows: number;
  current_rate: number | null;
  world_price_at: string | null;
  estimate: number | null;
  likely_low: number | null;
  likely_high: number | null;
  all_tests: TestRecord | null;
  recent_tests: TestRecord | null;
  news_test: {
    tests: number;
    required_tests: number;
    average_error_with_news: number;
    average_error_without_news: number;
  } | null;
  uses_news: boolean;
  /** How far the world price in rupees has moved since the current rate came out. */
  world_change_pct: number | null;
  days: Array<{
    date: string;
    rate: number;
    change: number;
    estimate: number | null;
    news_up: number | null;
    news_down: number | null;
  }>;
}

const REFRESH_MS = 5 * 60_000;

const formatRupees = (value: number) => `₹${formatPrice(value, 0)}`;

function changeText(estimate: number, current: number): string {
  const change = Math.round(estimate - current);
  if (Math.abs(change) < 10) return "About the same as the current rate";
  return `${formatRupees(Math.abs(change))} ${change > 0 ? "above" : "below"} the current rate`;
}

function worldText(pct: number): string {
  if (Math.abs(pct) < 0.05) return "World gold, in rupees, has hardly moved since the current rate was set.";
  return `World gold, in rupees, has ${pct > 0 ? "risen" : "fallen"} ${Math.abs(pct).toFixed(1)}% since the current rate was set.`;
}

export function NextRatePanel() {
  const [data, setData] = useState<NextRate | null>(null);
  const [loadedAt, setLoadedAt] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      try {
        const res = await fetch(apiUrl("/api/predictions/next-rate"), { cache: "no-store", signal: controller.signal });
        if (!res.ok) throw new Error(`The server answered with error ${res.status}.`);
        const json = (await res.json()) as NextRate;
        setLoadedAt(Date.now());
        // A backend started before the website was updated sends no days
        setData({ ...json, days: json.days ?? [], world_change_pct: json.world_change_pct ?? null });
        setError(null);
      } catch (err: unknown) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      }
    };
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const accuracy = data?.all_tests;
  return (
    <section className="mt-6 border border-[#CFC8B8] bg-[#F7F5F0]">
      <h2 className={`px-4 py-2 text-base font-bold sm:px-5 ${band}`}>Next 22K gold rate, estimated</h2>
      <div className="grid gap-x-12 gap-y-6 p-4 sm:p-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div>
          {error ? <p role="alert" className="mb-4 text-sm text-[#B42318]">The estimate could not be loaded. {error}</p> : null}
          {!data && !error ? <p className="text-sm text-[#5A5548]">Working out the estimate…</p> : null}

          {data?.status === "COLLECTING" ? (
            <p className="text-sm">
              {data.training_rows} of the {data.required_rows} past rates it needs are ready.
            </p>
          ) : null}
          {data?.status === "WORLD_PRICE_TOO_OLD" ? (
            <p className="text-sm text-[#9A3412]">
              No estimate right now: the last world gold price is from {dayAndTime(parseTime(data.world_price_at), loadedAt)}. Collect KJPL&rsquo;s
              rates again to get one.
            </p>
          ) : null}

          {data?.estimate && data.current_rate && data.likely_low && data.likely_high ? (
            <>
              <div className="text-5xl font-bold tabular-nums text-[#1B1812]">{formatRupees(data.estimate)}</div>
              <p className="mt-2 text-lg">
                {changeText(data.estimate, data.current_rate)} of {formatRupees(data.current_rate)}
              </p>
              <p className="mt-1">
                Likely between {formatRupees(data.likely_low)} and {formatRupees(data.likely_high)}
              </p>
              <p className="mt-4 max-w-[60ch] text-sm text-[#5A5548]">
                {data.world_change_pct !== null ? `${worldText(data.world_change_pct)} ` : ""}
                The estimate follows the world gold price, so it moves through the day. Last worked out with the price
                from {dayAndTime(parseTime(data.world_price_at), loadedAt)}.
              </p>
            </>
          ) : null}
          <p className="mt-4 max-w-[60ch] text-sm text-[#5A5548]">Per gram, before GST. An experiment, not advice.</p>
        </div>

        {data && data.days.length > 0 ? (
          <table className="w-full self-start text-left text-sm tabular-nums sm:text-base">
            <caption className="mb-2 text-left">
              <span className="block font-bold">Day by day</span>
              <span className="block text-sm text-[#5A5548]">
                &ldquo;Estimated before&rdquo; is what this method gives using only what was known 30 minutes before that rate.
              </span>
            </caption>
            <thead className="text-sm text-[#5A5548]">
              <tr className="border-b border-[#CFC8B8]">
                <th scope="col" className="py-2 pr-1.5 sm:pr-3 font-medium">Day</th>
                <th scope="col" className="py-2 pr-1.5 sm:pr-3 text-right font-medium">22K rate</th>
                <th scope="col" className="py-2 pr-1.5 sm:pr-3 text-right font-medium">Change</th>
                <th scope="col" className="py-2 pr-1.5 sm:pr-3 text-right font-medium">Estimated before</th>
                <th scope="col" className="hidden py-2 text-right font-medium sm:table-cell">News up / down</th>
              </tr>
            </thead>
            <tbody>
              {data.days.map((day) => (
                <tr key={day.date} className="border-b border-[#DDD7C9]">
                  <th scope="row" className="whitespace-nowrap py-2 pr-1.5 sm:pr-3 font-medium">{dayName(day.date, loadedAt)}</th>
                  <td className="py-2 pr-1.5 sm:pr-3 text-right font-bold">{formatRupees(day.rate)}</td>
                  <td className="py-2 pr-1.5 sm:pr-3 text-right"><Change amount={day.change} /></td>
                  <td className="py-2 pr-1.5 sm:pr-3 text-right">{day.estimate === null ? "–" : formatRupees(day.estimate)}</td>
                  <td className="hidden py-2 text-right sm:table-cell">
                    {day.news_up === null ? <span aria-label="No news collected">–</span> : `${day.news_up} / ${day.news_down}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </div>

      {data && accuracy ? (
        <div className="border-t border-[#DDD7C9] px-4 py-3 text-sm text-[#5A5548] sm:px-5">
          <p className="max-w-[95ch]">
            How good is it? Tested on the last {accuracy.tests} rates, using only what was known before each one, it was{" "}
            {formatRupees(Math.round(accuracy.average_error))} off on average. Guessing &ldquo;no change&rdquo; was{" "}
            {formatRupees(Math.round(accuracy.average_error_if_unchanged))} off. It got up or down right {accuracy.direction_right} times
            out of {accuracy.direction_tests}, and it learns from every new rate.
          </p>
          {data.news_test ? (
            <p className="mt-1 max-w-[95ch]">
              {data.uses_news
                ? "News is making it more accurate, so the estimate uses the news too."
                : `News has not made it more accurate so far (${data.news_test.tests} rates tested), so the estimate does not use it yet.`}
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
