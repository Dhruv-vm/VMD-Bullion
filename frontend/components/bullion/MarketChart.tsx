"use client";

import React, { useId } from "react";
import { rupees } from "../../lib/rate-board";
import { gapsIn, nearest, placesOf, scaleFor, shortDay } from "../../lib/rate-chart";
import { type ChartProps, DayPicker } from "./DayPicker";

const plain = (rate: number) => rupees(rate).slice(1);

/** Every rate of a month or longer as one line, with its highest and lowest marked and the latest in a gold bar on the price scale. */
export function MarketChart(chart: ChartProps) {
  const fade = useId();
  const { days, at, picked } = chart;
  const last = days.length - 1;
  const rates = days.map((d) => d.rate);
  const scale = scaleFor(rates);
  const [bottom, top] = [scale[0], scale[scale.length - 1]];
  const places = placesOf(days);
  const y = (rate: number) => 100 - ((rate - bottom) / (top - bottom)) * 100;
  const point = (i: number) => `${places[i] * 100},${y(rates[i])}`;

  // The solid line stops at a gap and starts again after it
  const gaps = gapsIn(days);
  const pieces: number[][] = [[]];
  days.forEach((d, i) => {
    pieces[pieces.length - 1].push(i);
    if (gaps.some(([from]) => from === d)) pieces.push([]);
  });

  const ends = [
    { i: rates.lastIndexOf(Math.max(...rates)), place: "bottom-2.5" },
    { i: rates.lastIndexOf(Math.min(...rates)), place: "top-2.5" },
  ].filter(({ i }) => i !== last);
  // The first and the last day, and two between them
  const marks = [...new Set([0, 1 / 3, 2 / 3, 1].map((p) => nearest(places, p)))];

  return (
    <>
      <div className="bg-ivory pb-3 pl-3 pt-8">
        <div className="flex">
          <DayPicker {...chart} places={places} className="h-52 flex-1 sm:h-60">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" className="absolute inset-0 h-full w-full overflow-visible">
              <defs>
                <linearGradient id={fade} x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stopColor="var(--metal)" stopOpacity="0.7" />
                  <stop offset="1" stopColor="var(--metal)" stopOpacity="0.12" />
                </linearGradient>
              </defs>
              {scale.map((price) => (
                <line key={price} x1="0" x2="100" y1={y(price)} y2={y(price)} stroke="var(--color-line)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
              ))}
              <g className="rate-line">
                {pieces.map((piece) => (
                  <React.Fragment key={piece[0]}>
                    <path d={`M${places[piece[0]] * 100},100L${piece.map(point).join("L")}L${places[piece[piece.length - 1]] * 100},100Z`} fill={`url(#${fade})`} />
                    <polyline points={piece.map(point).join(" ")} fill="none" stroke="var(--color-maroon)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                  </React.Fragment>
                ))}
                {gaps.map(([from, to]) => (
                  <polyline key={from.date} points={`${point(days.indexOf(from))} ${point(days.indexOf(to))}`} fill="none" stroke="var(--color-maroon)" strokeWidth="2" strokeDasharray="2 6" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                ))}
              </g>
              <line x1={places[last] * 100} x2="106" y1={y(rates[last])} y2={y(rates[last])} stroke="var(--color-maroon)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            </svg>
            {ends.map(({ i, place }) => (
              <span key={place} aria-hidden="true" className="absolute" style={{ left: `${places[i] * 100}%`, top: `${y(rates[i])}%` }}>
                <span className="absolute h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-maroon" />
                <span className={`absolute whitespace-nowrap text-sm font-semibold tabular-nums ${place} ${places[i] < 0.12 ? "-left-1" : places[i] > 0.88 ? "-right-1" : "-translate-x-1/2"}`}>{plain(rates[i])}</span>
              </span>
            ))}
            {picked ? <span className="absolute -top-5 bottom-0 w-px bg-maroon" style={{ left: `${places[at] * 100}%` }} /> : null}
            <span
              className="absolute h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-maroon bg-metal"
              style={{ left: `${places[at] * 100}%`, top: `${y(rates[at])}%` }}
            />
          </DayPicker>
          <div aria-hidden="true" className="relative w-[4.25rem] shrink-0 text-xs tabular-nums text-muted">
            {scale.filter((price) => Math.abs(y(price) - y(rates[last])) > 13).map((price) => (
              <span key={price} className="absolute right-2.5 -translate-y-1/2" style={{ top: `${y(price)}%` }}>{plain(price)}</span>
            ))}
            <span className="bar-tag absolute right-1 grid h-6 w-[3.4rem] -translate-y-1/2 place-items-center bg-metal text-xs font-bold text-maroon" style={{ top: `${y(rates[last])}%` }}>{plain(rates[last])}</span>
          </div>
        </div>
        <div aria-hidden="true" className="mt-7 flex justify-between pr-[4.25rem] text-sm text-muted">
          {marks.map((i) => <span key={days[i].date}>{shortDay(days[i].date)}</span>)}
        </div>
      </div>
      {gaps.map(([from, to]) => (
        <p key={from.date} className="mt-4 text-sm text-muted">Dotted: no rates were saved between {shortDay(from.date)} and {shortDay(to.date)}.</p>
      ))}
    </>
  );
}
