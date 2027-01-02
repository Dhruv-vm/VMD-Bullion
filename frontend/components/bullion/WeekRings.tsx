"use client";

import React from "react";
import { type DailyRate, rupees } from "../../lib/rate-board";
import { type ChartProps, DayPicker } from "./DayPicker";

const weekday = (date: string) => new Date(`${date}T12:00:00+05:30`).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short" });

/** Seven rings on a line. Under each one: its day, its rate and how much it moved. The day being read stands in a gold bar. */
export function WeekChart({ before, ...chart }: ChartProps & { before?: DailyRate }) {
  const { days, at } = chart;
  const rates = days.map((d) => d.rate);
  const [low, high] = [Math.min(...rates), Math.max(...rates)];
  const places = days.map((_, i) => (i + 0.5) / days.length);
  const y = (rate: number) => (high === low ? 50 : 84 - ((rate - low) / (high - low)) * 66);
  const line = days.map((d, i) => `${places[i] * 100},${y(d.rate)}`).join(" ");
  const width = `${100 / days.length}%`;

  return (
    <DayPicker {...chart} places={places} className="bg-ivory pb-3">
      <div className="relative h-48 sm:h-56">
        <span aria-hidden="true" className="bar-column absolute inset-y-0 bg-metal/45" style={{ left: `${(at / days.length) * 100}%`, width }} />
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" className="rate-line absolute inset-0 h-full w-full">
          <polyline points={line} fill="none" stroke="var(--color-maroon)" strokeWidth="3" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        </svg>
        {days.map((d, i) => (
          <span
            key={d.date}
            className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-maroon ${i === at ? "h-5 w-5 bg-metal" : "h-3 w-3 bg-ivory"}`}
            style={{ left: `${places[i] * 100}%`, top: `${y(d.rate)}%` }}
          />
        ))}
      </div>
      <div aria-hidden="true" className="flex border-t-2 border-maroon pt-2 text-center">
        {days.map((d, i) => {
          const from = i === 0 ? before : days[i - 1];
          const moved = from ? Math.round((d.rate - from.rate) * 100) / 100 : null;
          return (
            <span key={d.date} className="leading-snug" style={{ width }}>
              <span className={`block text-sm ${i === at ? "font-semibold text-maroon" : "text-muted"}`}>{weekday(d.date)} <span className="block sm:inline">{Number(d.date.slice(8))}</span></span>
              <span className={`mt-1.5 block text-xs tabular-nums tracking-tight min-[360px]:text-[0.8125rem] sm:text-sm ${i === at ? "font-bold text-maroon" : "font-medium"}`}>{rupees(d.rate).slice(1)}</span>
              <span className={`block text-xs tabular-nums sm:text-[0.8125rem] ${!moved ? "text-muted" : moved > 0 ? "text-up" : "text-down"}`}>{moved === null ? "" : moved === 0 ? "same" : `${moved > 0 ? "+" : "−"}${rupees(Math.abs(moved)).slice(1)}`}</span>
            </span>
          );
        })}
      </div>
    </DayPicker>
  );
}
