"use client";

import React, { useEffect, useState } from "react";
import { apiUrl } from "../../lib/api";
import { GrtRate, dayAndTime, formatPrice, grtRows, parseTime } from "../../lib/rate-board";
import { PriceList, SidePanel } from "./SidePanel";

const REFRESH_MS = 5 * 60_000;

/** GRT's rates, which are read every 30 minutes. Hidden until there are some. */
export function GrtPanel() {
  const [data, setData] = useState<{ rates: GrtRate[]; loadedAt: number } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      try {
        const res = await fetch(apiUrl("/api/bullion/provider-rates?provider=grt"), { cache: "no-store", signal: controller.signal });
        if (res.ok) setData({ rates: (await res.json()) as GrtRate[], loadedAt: Date.now() });
      } catch {
        // Keep the last rates with their time; the next refresh tries again
      }
    };
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const rows = grtRows(data?.rates ?? []);
  if (!data || rows.length === 0) return null;
  const checked = Math.max(...data.rates.map((r) => parseTime(r.observed_at) ?? 0));
  return (
    <SidePanel
      title="GRT Jewellers"
      note={`₹ per gram, before GST and making charges. Checked ${dayAndTime(checked, data.loadedAt)}`}
      // In the two-column layout this tall panel sits beside the two short ones, so no gap is left next to it
      className="md:col-start-2 md:row-span-2 md:row-start-1 xl:col-start-auto xl:row-span-1 xl:row-start-auto"
    >
      <PriceList rows={rows.map((r) => ({ label: r.label, price: formatPrice(r.price, 0) }))} />
    </SidePanel>
  );
}
