import React from "react";
import { DailyRate, dayName, formatPrice } from "../../lib/rate-board";
import { SectionTitle } from "./Section";

const SHOWN = 7;

/** The last seven 22K rates as a line. Every point carries its price, so the axis doesn't need numbers. */
export function WeekChart({ days, now }: { days: DailyRate[]; now: number }) {
  const shown = days.slice(0, SHOWN).reverse();
  if (shown.length < 2) return null;
  const rates = shown.map((d) => d.rate);
  const [low, high] = [Math.min(...rates), Math.max(...rates)];
  const x = (i: number) => ((i + 0.5) / shown.length) * 100;
  const y = (rate: number) => (high === low ? 50 : 76 - ((rate - low) / (high - low)) * 52);
  const last = shown.length - 1;
  // At a low point the line comes from above on both sides, so the label goes under it
  const isDip = (i: number) => (i === 0 || rates[i - 1] > rates[i]) && (i === last || rates[i + 1] > rates[i]);
  const weekday = (date: string) => new Date(`${date}T12:00:00+05:30`).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short" });
  const total = Math.round(rates[last] - rates[0]);

  return (
    <div>
      <SectionTitle
        id="week-title"
        note={
          total === 0
            ? `22K gold is where it was on ${dayName(shown[0].date, now)}.`
            : `22K gold is ₹${formatPrice(Math.abs(total), 0)} a gram ${total > 0 ? "higher" : "lower"} than on ${dayName(shown[0].date, now)}.`
        }
      >
        The last {shown.length} rates
      </SectionTitle>
      <figure aria-label={shown.map((d) => `${dayName(d.date, now)} ₹${formatPrice(d.rate, 0)}`).join(", ")} role="img">
        <div className="relative h-64 bg-ivory" aria-hidden="true">
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full">
            <polyline
              points={shown.map((d, i) => `${x(i)},${y(d.rate)}`).join(" ")}
              fill="none"
              stroke="var(--color-maroon)"
              strokeWidth="3"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          {shown.map((d, i) => (
            <div key={d.date} className="absolute" style={{ left: `${x(i)}%`, top: `${y(d.rate)}%` }}>
              <span className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-maroon ${i === last ? "h-5 w-5 bg-gold" : "h-3 w-3 bg-ivory"}`} />
              <span className={`absolute ${isDip(i) ? "top-3.5" : "bottom-3.5"} -translate-x-1/2 tabular-nums ${i === last ? "text-sm font-bold sm:text-base" : "text-xs sm:text-sm"}`}>{formatPrice(d.rate, 0)}</span>
            </div>
          ))}
        </div>
        <div className="mt-2 grid text-center text-sm text-muted" style={{ gridTemplateColumns: `repeat(${shown.length}, minmax(0, 1fr))` }} aria-hidden="true">
          {shown.map((d) => (
            <span key={d.date}>
              {weekday(d.date)}
              <span className="block">{Number(d.date.slice(8))}</span>
            </span>
          ))}
        </div>
      </figure>
    </div>
  );
}
