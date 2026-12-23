import React from "react";
import { dayAndTime, formatPrice } from "../../lib/rate-board";
import type { SiteData } from "../../lib/site";
import { PriceList, SidePanel } from "./SidePanel";

/** GRT's rates. Hidden until there are some. */
export function GrtPanel({ grt, now }: { grt: SiteData["grt"]; now: number }) {
  if (!grt) return null;
  return (
    <SidePanel
      title="GRT Jewellers"
      note={`₹ per gram, before GST and making charges. Checked ${dayAndTime(grt.checkedAt, now)}`}
      // In the two-column layout this tall panel sits beside the two short ones, so no gap is left next to it
      className="md:col-start-2 md:row-span-2 md:row-start-1 xl:col-start-auto xl:row-span-1 xl:row-start-auto"
    >
      <PriceList rows={grt.rows.map((r) => ({ label: r.label, price: formatPrice(r.price, 0) }))} />
    </SidePanel>
  );
}
