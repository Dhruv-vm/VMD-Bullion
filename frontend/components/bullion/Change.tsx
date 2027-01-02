import React from "react";
import { rupees } from "../../lib/rate-board";

/** A rise or fall in rupees: arrow, amount and colour, so it doesn't rely on colour alone. */
/** `plain` is for the gold bar, where green and red are too hard to read. */
export function Change({ amount, plain = false }: { amount: number; plain?: boolean }) {
  const rounded = Math.round(amount * 100) / 100; // silver can move by 50 paise
  if (rounded === 0) return <span className="whitespace-nowrap">No change</span>;
  const up = rounded > 0;
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-semibold tabular-nums ${plain ? "" : up ? "text-up" : "text-down"}`}>
      <svg viewBox="0 0 10 8" className={`h-2 w-2.5 shrink-0 ${up ? "" : "rotate-180"}`} fill="currentColor" aria-hidden="true">
        <path d="M5 0 10 8H0z" />
      </svg>
      <span className="sr-only">{up ? "Up" : "Down"}</span>{rupees(Math.abs(rounded))}
    </span>
  );
}
