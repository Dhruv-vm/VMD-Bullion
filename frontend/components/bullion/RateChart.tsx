"use client";

import React, { useState } from "react";
import { type DailyRate, METALS, type Metal, dayName, rupees } from "../../lib/rate-board";
import { type RangeId, daysIn, rangesFor, shortDay } from "../../lib/rate-chart";
import { Change } from "./Change";
import { MarketChart } from "./MarketChart";
import { SectionTitle, focusRing } from "./Section";
import { WeekChart } from "./WeekRings";

const TITLES: Record<RangeId, string> = {
  week: "The last 7 rates",
  month: "The last month",
  quarter: "The last 3 months",
  half: "The last 6 months",
  year: "The last year",
};

/** The rates of one metal over time: the rate of the chosen day on top, then the week as seven rings, or a market chart for anything longer. */
export function RateChart({ metal, days, now }: { metal: Metal; days: DailyRate[]; now: number }) {
  const [wanted, setWanted] = useState<RangeId>("week");
  const [picked, setPicked] = useState<string | null>(null);
  const ranges = rangesFor(days);
  const range = ranges.find((r) => r.id === wanted) ?? ranges[0];
  const shown = range ? daysIn(range.id, days) : [];
  if (shown.length < 2) return null;

  const last = shown.length - 1;
  const found = shown.findIndex((d) => d.date === picked);
  const at = found === -1 ? last : found;
  const day = shown[at];
  const change = Math.round((day.rate - shown[0].rate) * 100) / 100;
  const chart = { label: `${METALS[metal].name} on each day`, days: shown, at, picked: found !== -1, now, onPick: (i: number | null) => setPicked(i === null ? null : shown[i].date) };

  return (
    <div className="panel">
      <SectionTitle id="history-title">{TITLES[range.id]}</SectionTitle>
      {ranges.length > 1 ? (
        <div role="group" aria-label="Period" className="mb-6 flex gap-2">
          {ranges.map((r) => (
            <button
              key={r.id}
              type="button"
              aria-pressed={r.id === range.id}
              onClick={() => {
                setWanted(r.id);
                setPicked(null);
              }}
              className={`min-h-11 flex-1 whitespace-nowrap border-2 border-maroon px-1 text-sm font-semibold sm:text-base ${focusRing} ${r.id === range.id ? "bg-maroon text-ivory" : "text-maroon hover:bg-maroon/10"}`}
            >
              {r.label}
            </button>
          ))}
        </div>
      ) : null}
      <div className="mb-4 flex items-end justify-between gap-3">
        <p>
          <span className="block font-display text-[1.75rem] font-bold leading-tight tabular-nums tracking-tight text-maroon">{rupees(day.rate)}</span>
          <span className="text-muted">{dayName(day.date, now)}</span>
        </p>
        <p className="whitespace-nowrap text-right">
          <span className="block text-lg"><Change amount={change} /></span>
          <span className="text-muted">since {shortDay(shown[0].date)}</span>
        </p>
      </div>
      {range.id === "week" ? <WeekChart key={metal} {...chart} before={days[shown.length]} /> : <MarketChart key={`${metal}-${range.id}`} {...chart} />}
    </div>
  );
}
