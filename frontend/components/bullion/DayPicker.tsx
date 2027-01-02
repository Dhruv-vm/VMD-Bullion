"use client";

import React from "react";
import { type DailyRate, dayName, rupees } from "../../lib/rate-board";
import { nearest } from "../../lib/rate-chart";
import { focusRing } from "./Section";

export interface ChartProps {
  label: string;
  /** Oldest first */
  days: DailyRate[];
  /** The day being read, the latest unless one is picked */
  at: number;
  picked: boolean;
  now: number;
  onPick: (i: number | null) => void;
}

/** The part of a chart to slide along with a finger or the mouse, or to step through with the arrow keys. `places` is where each day sits, 0 to 1. */
export function DayPicker({ label, days, at, now, onPick, places, className, children }: Omit<ChartProps, "picked"> & { places: number[]; className: string; children: React.ReactNode }) {
  const last = days.length - 1;
  const pick = (e: React.PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    onPick(nearest(places, (e.clientX - box.left) / box.width));
  };
  const onKeyDown = (e: React.KeyboardEvent) => {
    const to = { ArrowLeft: at - 1, ArrowDown: at - 1, ArrowRight: at + 1, ArrowUp: at + 1, Home: 0, End: last }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    onPick(Math.max(0, Math.min(last, to)));
  };
  return (
    <div
      role="slider"
      tabIndex={0}
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={last}
      aria-valuenow={at}
      aria-valuetext={`${dayName(days[at].date, now)}, ${rupees(days[at].rate)}`}
      onPointerDown={pick}
      onPointerMove={pick}
      onPointerLeave={(e) => e.pointerType === "mouse" && onPick(null)}
      onPointerCancel={() => onPick(null)}
      onKeyDown={onKeyDown}
      onBlur={() => onPick(null)}
      className={`relative cursor-crosshair touch-pan-y select-none ${focusRing} ${className}`}
    >
      {children}
    </div>
  );
}
