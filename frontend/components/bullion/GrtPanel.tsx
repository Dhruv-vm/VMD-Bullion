import React from "react";
import { type Metal, dayAndTime, formatPrice } from "../../lib/rate-board";
import type { SiteData } from "../../lib/site";
import { PriceList, SidePanel } from "./SidePanel";

const rowsFor = (grt: SiteData["grt"], metal: Metal) => grt?.rows.filter((r) => metal === "gold" || r.label === "Silver") ?? [];

/** Whether there are any GRT rates to show for this metal. */
export const hasGrt = (grt: SiteData["grt"], metal: Metal) => rowsFor(grt, metal).length > 0;

/** GRT's rates. Hidden until there are some. */
export function GrtPanel({ metal, grt, now }: { metal: Metal; grt: SiteData["grt"]; now: number }) {
  const rows = rowsFor(grt, metal);
  if (!grt || rows.length === 0) return null;
  return (
    <SidePanel
      title="GRT Jewellers"
      note={`₹ per gram, before GST and making charges. Checked ${dayAndTime(grt.checkedAt, now)}`}
      // In the two-column layout this tall panel sits beside the two short ones, so no gap is left next to it
      className={metal === "silver" ? "" : "md:col-start-2 md:row-span-2 md:row-start-1 xl:col-start-auto xl:row-span-1 xl:row-start-auto"}
    >
      <PriceList rows={rows.map((r) => ({ label: r.label, price: formatPrice(r.price, 0) }))} />
    </SidePanel>
  );
}
