"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  BoardRate,
  BoardRow,
  buildBoardGroups,
  clockTime,
  dayAndTime,
  dayRange,
  findMoves,
  findRate,
  formatPrice,
  isOutOfDate,
  newestCheck,
  Moves,
  parseTime,
  rangePosition,
  rateKey,
} from "../../lib/rate-board";
import { SectionTitle } from "./Section";
import { PriceList, SidePanel } from "./SidePanel";

interface LiveRateBoardProps {
  rates: BoardRate[];
  /** The server's time, to start the clocks from. */
  now: number;
  /** More panels for the right-hand column. */
  aside?: React.ReactNode;
}

const CLOCKS: Array<[string, string]> = [
  ["New York", "America/New_York"],
  ["London", "Europe/London"],
  ["Dubai", "Asia/Dubai"],
];

const LONDON_FIXES: Array<[string, string]> = [
  ["london_gold_am", "Gold, morning"],
  ["london_gold_pm", "Gold, afternoon"],
  ["london_silver", "Silver"],
];

const cell = "py-3 pl-2 text-right sm:pl-4";

function Price({ value, decimals, move, old }: { value: number; decimals: number; move?: "up" | "down"; old?: boolean }) {
  // Coloured the instant it changes, then fades back when the flash ends
  const color = move === "up" ? "bg-up text-white" : move === "down" ? "bg-down text-white" : old ? "text-muted" : "text-ink";
  return (
    <span className={`-mr-1.5 inline-flex items-center justify-end gap-1.5 whitespace-nowrap px-1.5 py-1 text-lg font-bold tabular-nums sm:text-2xl ${move ? "" : "transition-colors duration-500 motion-reduce:transition-none"} ${color}`}>
      {/* The arrow keeps its space, so prices don't shift when they flash */}
      <svg viewBox="0 0 10 8" className={`h-2 w-2.5 shrink-0 ${move === "down" ? "rotate-180" : ""} ${move ? "" : "invisible"}`} fill="currentColor" aria-hidden="true">
        <path d="M5 0 10 8H0z" />
      </svg>
      {formatPrice(value, decimals)}
    </span>
  );
}

/** The day's low and high, with a marker for where the price is now. */
function DayRange({ rate, range }: { rate: BoardRate; range: { high: string; low: string } }) {
  return (
    <div className="tabular-nums">
      <div className="relative h-1.5 bg-line" aria-hidden="true">
        <span className="absolute -top-1 h-3.5 w-1.5 -translate-x-1/2 bg-maroon" style={{ left: `${rangePosition(rate)}%` }} />
      </div>
      <div className="mt-2 flex justify-between gap-3 text-sm text-muted">
        <span><span className="sr-only">Low </span>{range.low}</span>
        <span><span className="sr-only">High </span>{range.high}</span>
      </div>
    </div>
  );
}

const FLASH_MS = 3000;

/** Compares each new set of prices with the last one, and clears the result after a moment. */
function useMoves(rates: BoardRate[]): Moves {
  const [seen, setSeen] = useState(rates);
  const [moves, setMoves] = useState<Moves>({});
  if (rates !== seen) {
    setSeen(rates);
    setMoves(findMoves(seen, rates));
  }
  useEffect(() => {
    if (Object.keys(moves).length === 0) return;
    const timer = setTimeout(() => setMoves({}), FLASH_MS);
    return () => clearTimeout(timer);
  }, [moves]);
  return moves;
}

export function LiveRateBoard({ rates, now: serverNow, aside }: LiveRateBoardProps) {
  const [now, setNow] = useState(serverNow);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const groups = useMemo(() => buildBoardGroups(rates), [rates]);
  const newest = useMemo(() => newestCheck(rates), [rates]);
  const moves = useMoves(rates);

  const renderRow = (row: BoardRow) => {
    const { rate, decimals } = row;
    const old = rate ? isOutOfDate(rate, newest) : false;
    const move = rate ? moves[rateKey(rate)] : undefined;
    const range = old ? null : dayRange(rate, decimals);
    return (
      <tr key={row.key} className="border-t border-line align-middle">
        <th scope="row" className="py-3 pr-2 text-left font-normal">
          <span className="block font-semibold sm:text-lg">{row.title}</span>
          <span className="block text-sm text-muted">{row.unit}</span>
          {row.note ? <span className="block max-w-64 text-sm text-muted">{row.note}</span> : null}
          {rate && old ? <span className="block text-sm font-medium text-down">Old price, from {dayAndTime(parseTime(rate.last_collected_at), now)}</span> : null}
          {rate && range ? <div className="mt-2.5 max-w-52 lg:hidden"><DayRange rate={rate} range={range} /></div> : null}
        </th>
        <td className={`${cell} hidden sm:table-cell`}>
          {rate?.buy_price ? <Price value={rate.buy_price} decimals={decimals} move={move?.buy} old={old} /> : <span className="text-muted" aria-label="Not quoted">–</span>}
        </td>
        <td className={cell}>
          {rate ? <Price value={rate.latest_price} decimals={decimals} move={move?.sell} old={old} /> : <span className="text-sm text-muted">No rate yet</span>}
          {rate?.buy_price ? <span className="mt-1 block text-sm tabular-nums text-muted sm:hidden">Buying {formatPrice(rate.buy_price, decimals)}</span> : null}
        </td>
        <td className="hidden w-[30%] py-3 pl-10 lg:table-cell">
          {rate && range ? <DayRange rate={rate} range={range} /> : <span className="text-muted" aria-label="Not available">–</span>}
        </td>
      </tr>
    );
  };

  return (
    <section aria-labelledby="live-title">
      <SectionTitle id="live-title" note="What traders pay for gold and silver right now. For jewellery, use the 22K rate above.">
        Live market prices
      </SectionTitle>
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-x-16 gap-y-12 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div>
          <table className="w-full">
            <caption className="sr-only">Live gold, silver and dollar prices</caption>
            <thead>
              <tr className="border-b-2 border-maroon text-sm text-muted sm:text-base">
                <th scope="col" className="py-2.5 text-left font-medium">Item</th>
                <th scope="col" className={`${cell} hidden font-medium sm:table-cell`}>Buying</th>
                <th scope="col" className={`${cell} font-medium`}>Selling</th>
                <th scope="col" className="hidden py-2.5 pl-10 text-left font-medium lg:table-cell">Today, low to high</th>
              </tr>
            </thead>
            {groups.map((group) => (
              <tbody key={group.key}>
                <tr>
                  <th scope="rowgroup" colSpan={4} className="pb-2 pt-6 text-left font-display text-base font-bold tracking-tight text-maroon">{group.title}</th>
                </tr>
                {group.rows.map(renderRow)}
              </tbody>
            ))}
          </table>
          <p className="mt-4 max-w-[75ch] text-sm text-muted">
            A price flashes green when it rises and red when it falls. Low and high for bars cover only this site&rsquo;s own
            checks today.
          </p>
        </div>

        <div className="grid gap-10 md:grid-cols-2 xl:grid-cols-1">
          <SidePanel title="London fix (LBMA)" note="$ per ounce, the latest set">
            <PriceList
              rows={LONDON_FIXES.map(([id, label]) => {
                const rate = findRate(rates, id);
                return { label, price: rate ? formatPrice(rate.latest_price, 2) : "–" };
              })}
            />
          </SidePanel>
          {aside}
          <SidePanel title="Time now">
            <dl className="grid grid-cols-3 gap-3">
              {CLOCKS.map(([city, zone]) => (
                <div key={city}>
                  <dt className="text-sm text-muted">{city}</dt>
                  <dd className="whitespace-nowrap font-semibold tabular-nums">{clockTime(now, zone)}</dd>
                </div>
              ))}
            </dl>
          </SidePanel>
        </div>
      </div>
    </section>
  );
}
