import React from "react";

/** The gold heading strip used across the page. */
export const band = "bg-[#D9BE74] text-[#2B2110]";

export function SidePanel({ title, note, className = "", children }: { title: string; note?: string; className?: string; children: React.ReactNode }) {
  return (
    <section className={`border border-[#CFC8B8] bg-[#F7F5F0] ${className}`}>
      <h2 className={`px-4 py-2 text-base font-bold ${band}`}>{title}</h2>
      <div className="px-4 py-3">{children}</div>
      {note ? <p className="px-4 pb-3 text-sm text-[#5A5548]">{note}</p> : null}
    </section>
  );
}

export function PriceList({ rows }: { rows: Array<{ label: string; price: string }> }) {
  return (
    <dl>
      {rows.map(({ label, price }) => (
        <div key={label} className="flex items-baseline justify-between border-t border-[#DDD7C9] py-2 first:border-t-0">
          <dt className="font-medium">{label}</dt>
          <dd className="text-lg font-bold tabular-nums">{price}</dd>
        </div>
      ))}
    </dl>
  );
}
