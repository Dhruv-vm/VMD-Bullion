import React from "react";
import { type BoardRate, findRate, formatPrice, rupees } from "../../lib/rate-board";
import { SectionTitle } from "./Section";

function Fact({ value, children }: { value: string; children: React.ReactNode }) {
  return (
    <div className="border-t-2 border-maroon pt-4">
      <dt className="font-display text-2xl font-bold tracking-tight text-maroon">{value}</dt>
      <dd className="mt-1.5 max-w-[34ch]">{children}</dd>
    </div>
  );
}

/**
 * In place of the gold estimate. The same model was tried on silver on 24 December 2026: over 42 past rates it missed by
 * ₹2.42 a gram, and saying "no change" missed by ₹2.38. A guess that is no better than none is not shown.
 */
export function SilverCompare({ rates }: { rates: BoardRate[] }) {
  const ours = findRate(rates, "rate_silver")?.latest_price;
  const gold = findRate(rates, "rate_22k")?.latest_price;
  const world = findRate(rates, "world_silver_inr")?.latest_price;
  const contract = findRate(rates, "contract_silver")?.latest_price;
  if (!ours) return null;
  const bars = [
    { label: "World price", note: "Live, in rupees", perGram: world && world / 1000 },
    { label: "Indian contract", note: "Live", perGram: contract && contract / 1000 },
    { label: "Our rate", note: "Set by the trade, before GST", perGram: ours },
  ].flatMap((bar) => (bar.perGram ? [{ ...bar, perGram: bar.perGram }] : []));
  const most = Math.max(...bars.map((bar) => bar.perGram));
  return (
    <section aria-labelledby="next-title" className="panel">
      <SectionTitle id="next-title" note="What 1 gram of silver costs at each step. Our rate also covers import duty and other costs.">
        From the world price to ours
      </SectionTitle>
      <ul className="max-w-4xl space-y-6">
        {bars.map(({ label, note, perGram }) => (
          <li key={label}>
            <div className="flex items-baseline justify-between gap-4">
              <p><span className="text-lg font-semibold">{label}</span> <span className="text-sm text-muted max-sm:block">{note}</span></p>
              <p className="whitespace-nowrap font-display text-xl font-bold tabular-nums tracking-tight text-maroon sm:text-2xl">{rupees(Number(perGram.toFixed(2)))}</p>
            </div>
            <div className="mt-2 h-4 bg-maroon/10" aria-hidden="true"><div className={`h-full ${perGram === ours ? "bg-maroon" : "bg-focus"}`} style={{ width: `${(perGram / most) * 100}%` }} /></div>
          </li>
        ))}
      </ul>
      <dl className="mt-14 grid gap-x-10 gap-y-8 md:grid-cols-2">
        {world ? <Fact value={`${rupees(Math.round(ours - world / 1000))} a gram`}>is how far our rate is {ours >= world / 1000 ? "above" : "below"} the world price now.</Fact> : null}
        {gold ? <Fact value={`${formatPrice(gold / ours, 0)} g of silver`}>costs the same as 1 gram of 22K gold.</Fact> : null}
      </dl>
    </section>
  );
}
