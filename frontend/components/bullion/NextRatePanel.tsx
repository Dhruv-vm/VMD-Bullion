"use client";

import React, { useEffect, useState } from "react";
import { apiUrl } from "../../lib/api";
import { dayAndTime, formatPrice, parseTime } from "../../lib/rate-board";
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
}

const REFRESH_MS = 15 * 60_000;

const formatRupees = (value: number) => `₹${formatPrice(value, 0)}`;

function changeText(estimate: number, current: number): string {
  const change = Math.round(estimate - current);
  if (Math.abs(change) < 10) return "about the same as the current rate";
  return `${formatRupees(Math.abs(change))} ${change > 0 ? "above" : "below"} the current rate`;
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
        setData(json);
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

  return (
    <section className="mt-6 border border-[#CFC8B8] bg-[#F7F5F0]">
      <h2 className={`px-4 py-2 text-base font-bold sm:px-5 ${band}`}>Next 22K gold rate, estimated</h2>
      <div className="grid gap-x-12 gap-y-6 p-4 sm:p-5 lg:grid-cols-2">
        <div>
          <p className="max-w-[70ch] text-sm text-[#5A5548]">
            An experiment, not advice. It estimates the next Chennai (MJDTA) rate from how far the world gold price has
            moved since the last one{data?.uses_news ? ", and from the news of the past day" : ""}.
          </p>

          {error ? <p role="alert" className="mt-4 text-sm text-[#B42318]">The estimate could not be loaded. {error}</p> : null}
          {!data && !error ? <p className="mt-4 text-sm text-[#5A5548]">Working out the estimate…</p> : null}

          {data?.status === "COLLECTING" ? (
            <p className="mt-4 text-sm">
              {data.training_rows} of the {data.required_rows} past rates it needs are ready.
            </p>
          ) : null}
          {data?.status === "WORLD_PRICE_TOO_OLD" ? (
            <p className="mt-4 text-sm text-[#9A3412]">
              No estimate right now: the last world gold price is from {dayAndTime(parseTime(data.world_price_at), loadedAt)}. Collect KJPL&rsquo;s
              rates again to get one.
            </p>
          ) : null}

          {data?.estimate && data.current_rate && data.likely_low && data.likely_high ? (
            <div className="mt-5">
              <div className="text-4xl font-bold tabular-nums text-[#1B1812]">{formatRupees(data.estimate)}</div>
              <p className="mt-2 text-sm">
                Per gram before GST, {changeText(data.estimate, data.current_rate)} of {formatRupees(data.current_rate)}
              </p>
              <p className="mt-1 text-sm text-[#5A5548]">
                Likely between {formatRupees(data.likely_low)} and {formatRupees(data.likely_high)}, going by 8 in 10 past
                tests. World price from {dayAndTime(parseTime(data.world_price_at), loadedAt)}.
              </p>
            </div>
          ) : null}
        </div>

        {data?.all_tests && data.recent_tests ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <caption className="mb-2 text-left text-sm text-[#5A5548]">
                How it did on past rates, each predicted using only earlier data
              </caption>
              <thead className="text-[#5A5548]">
                <tr className="border-b border-[#CFC8B8]">
                  <th scope="col" className="py-2 pr-4 font-medium">Tested on</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Average miss</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Miss if you guess &ldquo;no change&rdquo;</th>
                  <th scope="col" className="py-2 font-medium">Up or down right</th>
                </tr>
              </thead>
              <tbody>
                {[
                  { label: `Last ${data.all_tests.tests} rates`, record: data.all_tests },
                  { label: `Last ${data.recent_tests.tests} rates`, record: data.recent_tests },
                ].map(({ label, record }) => (
                  <tr key={label} className="border-b border-[#DDD7C9] tabular-nums">
                    <th scope="row" className="py-2.5 pr-4 font-medium">{label}</th>
                    <td className="py-2.5 pr-4">{formatRupees(Math.round(record.average_error))}</td>
                    <td className="py-2.5 pr-4">{formatRupees(Math.round(record.average_error_if_unchanged))}</td>
                    <td className="py-2.5">
                      {record.direction_right} of {record.direction_tests}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-sm text-[#5A5548]">Trained on {data.training_rows} past rates. It retrains itself as new rates arrive.</p>
            {data.news_test ? (
              <p className="mt-2 text-sm text-[#5A5548]">
                News test: over {data.news_test.tests} rates, the average miss was {formatRupees(Math.round(data.news_test.average_error_with_news))} with
                news added and {formatRupees(Math.round(data.news_test.average_error_without_news))} without.{" "}
                {data.uses_news
                  ? "News is helping, so the estimate uses it."
                  : `The estimate will use news once it clearly helps over ${data.news_test.required_tests} or more.`}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>
    </section>
  );
}
