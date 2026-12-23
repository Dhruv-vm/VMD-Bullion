import React from "react";
import { formatPrice } from "../../lib/rate-board";

/** A rise or fall in rupees: arrow, amount and colour, so it doesn't rely on colour alone. */
export function Change({ amount }: { amount: number }) {
  const rounded = Math.round(amount);
  if (rounded === 0) return <span className="whitespace-nowrap font-medium">No change</span>;
  const up = rounded > 0;
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-bold tabular-nums ${up ? "text-[#1E7A34]" : "text-[#B42318]"}`}>
      <svg viewBox="0 0 10 8" className={`h-2 w-2.5 shrink-0 ${up ? "" : "rotate-180"}`} fill="currentColor" aria-hidden="true">
        <path d="M5 0 10 8H0z" />
      </svg>
      <span className="sr-only">{up ? "Up" : "Down"}</span>₹{formatPrice(Math.abs(rounded), 0)}
    </span>
  );
}
