import React from "react";

export function SidePanel({ title, note, className = "", children }: { title: string; note?: string; className?: string; children: React.ReactNode }) {
  return (
    <section className={`border-t-4 border-maroon pt-4 ${className}`}>
      <h3 className="font-display text-base font-bold tracking-tight text-maroon">{title}</h3>
      <div className="mt-2">{children}</div>
      {note ? <p className="mt-2 text-sm text-muted">{note}</p> : null}
    </section>
  );
}

export function PriceList({ rows }: { rows: Array<{ label: string; price: string }> }) {
  return (
    <dl>
      {rows.map(({ label, price }) => (
        <div key={label} className="flex items-baseline justify-between border-t border-line py-2 first:border-t-0">
          <dt>{label}</dt>
          <dd className="text-lg font-semibold tabular-nums">{price}</dd>
        </div>
      ))}
    </dl>
  );
}
