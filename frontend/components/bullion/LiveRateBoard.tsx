"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  BoardRate,
  BoardRow,
  buildBoardGroups,
  clockTime,
  dayAndTime,
  dayRange,
  exactTime,
  findMoves,
  findRate,
  formatPrice,
  isLive,
  isOutOfDate,
  newestCheck,
  Moves,
  parseTime,
  rateKey,
} from "../../lib/rate-board";
import { PriceList, SidePanel, band } from "./SidePanel";

interface LiveRateBoardProps {
  rates: BoardRate[];
  isConnected: boolean;
  /** More panels for the right-hand column. */
  aside?: React.ReactNode;
  /** Shown between the page title and the live board. */
  children?: React.ReactNode;
}

const CLOCKS: Array<[string, string]> = [
  ["New York", "America/New_York"],
  ["London", "Europe/London"],
  ["Dubai", "Asia/Dubai"],
];

const LONDON_FIXES: Array<[string, string]> = [
  ["LBMA_GOLD_AM_USD", "Gold, morning"],
  ["LBMA_GOLD_PM_USD", "Gold, afternoon"],
  ["LBMA_SILVER_USD", "Silver"],
];

const cell = "border-l border-[#B9B4A8] px-2 py-3 text-center sm:px-4";

function Price({ value, decimals, move, old }: { value: number; decimals: number; move?: "up" | "down"; old?: boolean }) {
  // Coloured the instant it changes, then fades back when the flash ends
  const color = move === "up" ? "bg-[#1E7A34] text-white" : move === "down" ? "bg-[#C9281C] text-white" : old ? "text-[#6B665B]" : "text-[#1B1812]";
  return (
    <span className={`inline-flex items-center justify-center gap-1.5 whitespace-nowrap px-2 py-1 text-lg font-bold tabular-nums sm:text-[1.65rem] sm:leading-8 ${move ? "" : "transition-colors duration-500 motion-reduce:transition-none"} ${color}`}>
      {/* The arrow keeps its space, so prices don't shift when they flash */}
      <svg viewBox="0 0 10 8" className={`h-2 w-2.5 shrink-0 ${move === "down" ? "rotate-180" : ""} ${move ? "" : "invisible"}`} fill="currentColor" aria-hidden="true">
        <path d="M5 0 10 8H0z" />
      </svg>
      {formatPrice(value, decimals)}
      <span className="w-2.5 shrink-0" aria-hidden="true" />
    </span>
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

export function LiveRateBoard({ rates, isConnected, aside, children }: LiveRateBoardProps) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const groups = useMemo(() => buildBoardGroups(rates), [rates]);
  const newest = useMemo(() => newestCheck(rates), [rates]);
  const moves = useMoves(rates);
  const live = isConnected && isLive(newest, now);

  const renderRow = (row: BoardRow, i: number) => {
    const { rate, decimals } = row;
    const old = rate ? isOutOfDate(rate, newest) : false;
    const move = rate ? moves[rateKey(rate)] : undefined;
    const range = old ? null : dayRange(rate, decimals);
    return (
      <tr key={row.key} className={i % 2 ? "bg-[#F4F2ED]" : "bg-[#E9E6DF]"}>
        <th scope="row" className="px-3 py-3 text-left font-normal sm:px-5">
          <span className="block text-[0.95rem] font-bold sm:text-lg">{row.title}</span>
          <span className="block text-sm text-[#5A5548]">{row.unit}</span>
          {rate && old ? <span className="block text-sm font-medium text-[#9A3412]">Old price, from {dayAndTime(parseTime(rate.last_collected_at), now)}</span> : null}
          {range ? (
            <span className="block text-sm tabular-nums text-[#5A5548] lg:hidden">
              High {range.high}, low {range.low}
            </span>
          ) : null}
        </th>
        <td className={`${cell} hidden sm:table-cell`}>
          {rate?.buy_price ? <Price value={rate.buy_price} decimals={decimals} move={move?.buy} old={old} /> : <span className="text-[#5A5548]" aria-label="Not quoted">–</span>}
        </td>
        <td className={cell}>
          {rate ? <Price value={rate.latest_price} decimals={decimals} move={move?.sell} old={old} /> : <span className="text-sm text-[#5A5548]">No rate yet</span>}
          {rate?.buy_price ? <span className="mt-1 block text-sm tabular-nums text-[#5A5548] sm:hidden">Buying {formatPrice(rate.buy_price, decimals)}</span> : null}
        </td>
        <td className={`${cell} hidden whitespace-nowrap font-semibold tabular-nums lg:table-cell`}>
          {range ? (
            <>
              {range.high} <span className="font-normal text-[#8A8373]">|</span> {range.low}
            </>
          ) : (
            <span className="font-normal text-[#5A5548]" aria-label="Not available">–</span>
          )}
        </td>
      </tr>
    );
  };

  return (
    <section aria-labelledby="rate-board-title">
      <div className="mb-5">
        <h1 id="rate-board-title" className="flex items-center gap-3 text-2xl font-bold sm:text-3xl">
          <svg viewBox="0 0 36 36" className="h-10 w-10 shrink-0 bg-[#2B2110] text-[#D9BE74]" fill="currentColor" aria-hidden="true">
            <path transform="translate(5 5) scale(.72)" d="M4 6 L12 28 L15 28 L20 14 L25 28 L28 28 L36 6 L31 6 L26.5 21 L22 8 L18 8 L13.5 21 L9 6 Z" />
          </svg>
          VMD Bullion
        </h1>
        <p className="mt-1 flex items-center gap-2 text-sm tabular-nums text-[#5A5548]">
          {live ? <span className="h-2 w-2 rounded-full bg-[#1E7A34]" aria-hidden="true" /> : null}
          {live && newest ? `Live from KJPL, updated ${exactTime(newest)}` : newest ? `Last checked ${dayAndTime(newest, now)}` : "No rates have been collected yet"}
          {isConnected ? "" : ". Reconnecting to the rates server"}
        </p>
      </div>

      {children}

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-[minmax(0,1fr)_21rem]">
        <div>
          <table className="w-full border border-[#CFC8B8]">
            <caption className="mb-3 text-left">
              <span className="block text-xl font-bold">Live market prices</span>
              <span className="block text-sm text-[#5A5548]">
                What traders pay for gold and silver right now, from KJPL. For jewellery, use the 22K rate above.
              </span>
            </caption>
            <thead>
              <tr className={`text-sm sm:text-lg ${band}`}>
                <th scope="col" className="px-3 py-3 text-left font-bold sm:px-5">Item</th>
                <th scope="col" className="hidden px-2 py-3 font-bold sm:table-cell">Buying rate</th>
                <th scope="col" className="px-2 py-3 font-bold">Selling rate</th>
                <th scope="col" className="hidden px-2 py-3 font-bold lg:table-cell">Today&rsquo;s high | low</th>
              </tr>
            </thead>
            {groups.map((group, g) => (
              <tbody key={group.key}>
                {g > 0 ? (
                  <tr className={band}>
                    <th scope="rowgroup" colSpan={4} className="px-3 py-1 text-left text-sm font-semibold sm:px-5">{group.title}</th>
                  </tr>
                ) : null}
                {group.rows.map(renderRow)}
              </tbody>
            ))}
          </table>
          <p className="mt-3 max-w-[75ch] text-sm text-[#5A5548]">
            A price flashes green when it rises and red when it falls. High and low for bars cover only this site&rsquo;s
            own checks today; the others are KJPL&rsquo;s.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-1">
          <SidePanel title="London fix (LBMA)" note="$ per ounce, the latest KJPL shows">
            <PriceList
              rows={LONDON_FIXES.map(([id, label]) => {
                const rate = findRate(rates, id);
                return { label, price: rate ? formatPrice(rate.latest_price, 2) : "–" };
              })}
            />
          </SidePanel>

          {aside}

          <section aria-label="World clocks" className="grid grid-cols-3 border border-[#CFC8B8] bg-[#F7F5F0] text-center self-start">
            {CLOCKS.map(([city, zone]) => (
              <div key={city} className="border-l border-[#DDD7C9] px-2 py-3 first:border-l-0">
                <div className="text-sm text-[#5A5548]">{city}</div>
                <div className="font-semibold tabular-nums" suppressHydrationWarning>{clockTime(now, zone)}</div>
              </div>
            ))}
          </section>
        </div>
      </div>
    </section>
  );
}
