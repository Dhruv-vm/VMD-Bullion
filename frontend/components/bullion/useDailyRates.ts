"use client";

import { useEffect, useState } from "react";
import { apiUrl } from "../../lib/api";
import { poll } from "../../lib/poll";
import { DailyRate } from "../../lib/rate-board";

const REFRESH_MS = 5 * 60_000;

/** MJDTA's last gold and silver rate of each day, newest first, and when they were read. */
export function useDailyRates(): { daily: Record<string, DailyRate[]>; now: number } {
  const [daily, setDaily] = useState<Record<string, DailyRate[]>>({});
  const [now, setNow] = useState(() => Date.now());

  useEffect(
    () =>
      poll(async (signal) => {
        setNow(Date.now());
        // When it fails, the rates still show, only without the change
        const res = await fetch(apiUrl("/api/bullion/daily-rates"), { cache: "no-store", signal });
        if (res.ok) setDaily((await res.json()) as Record<string, DailyRate[]>);
        return res.ok;
      }, REFRESH_MS),
    []
  );

  return { daily, now };
}
