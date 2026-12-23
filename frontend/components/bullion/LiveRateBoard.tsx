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

export function LiveRateBoard({ rates, isConnected, aside }: LiveRateBoardProps) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const groups = useMemo(() => buildBoardGroups(rates), [rates]);
  const newest = useMemo(() => newestCheck(rates), [rates]);
  const moves = useMoves(rates);
  const live = isConnected && isLive(newest, now);
  const gold = findRate(rates, "MJDTA_GOLD_22K");
  const goldGst = findRate(rates, "MJDTA_GOLD_22K_GST");
  const silver = findRate(rates, "MJDTA_SILVER");
  const silverGst = findRate(rates, "MJDTA_SILVER_GST");
  const published = parseTime(gold?.source_published_at);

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
            <span className="block text-sm tabular-nums text-[#5A5548] md:hidden">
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
        <td className={`${cell} hidden whitespace-nowrap font-semibold tabular-nums md:table-cell`}>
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
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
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
        <table className="w-full border border-[#C9A94F] text-center sm:w-auto">
          <caption className="sr-only">Chennai jewellers&rsquo; rate per gram, before GST</caption>
          <thead>
            <tr className="border-b border-[#C9A94F] text-sm text-[#5C4310]">
              <th scope="colgroup" colSpan={2} className="px-5 py-1.5 font-semibold">
                MJDTA rate per gram, before GST
                {published ? <span className="font-normal"> ({dayAndTime(published, now)})</span> : null}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr className="text-xl font-bold tabular-nums">
              <td className="border-r border-[#C9A94F] px-5 py-2">Gold 22K {gold ? formatPrice(gold.latest_price, 0) : "–"}</td>
              <td className="px-5 py-2">Silver {silver ? formatPrice(silver.latest_price, 0) : "–"}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_21rem]">
        <div>
          <table className="w-full border border-[#CFC8B8]">
            <caption className="sr-only">Today&rsquo;s gold, silver and dollar rates from KJPL</caption>
            <thead>
              <tr className={`text-sm sm:text-lg ${band}`}>
                <th scope="col" className="px-3 py-3 text-left font-bold sm:px-5">Description</th>
                <th scope="col" className="hidden px-2 py-3 font-bold sm:table-cell">Buying rate</th>
                <th scope="col" className="px-2 py-3 font-bold">Selling rate</th>
                <th scope="col" className="hidden px-2 py-3 font-bold md:table-cell">High | low</th>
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
          <SidePanel title="MJDTA rate" note="Chennai jewellers’ rate, ₹ per gram">
            <table className="w-full tabular-nums">
              <thead className="text-sm text-[#5A5548]">
                <tr>
                  <th scope="col"><span className="sr-only">Metal</span></th>
                  <th scope="col" className="pb-1 text-right font-medium">Before GST</th>
                  <th scope="col" className="pb-1 text-right font-medium">With GST</th>
                </tr>
              </thead>
              <tbody>
                {([["Gold 22K", gold, goldGst], ["Silver", silver, silverGst]] as const).map(([label, net, gross]) => (
                  <tr key={label} className="border-t border-[#DDD7C9]">
                    <th scope="row" className="py-2 text-left font-medium">{label}</th>
                    <td className="py-2 text-right text-lg font-bold">{net ? formatPrice(net.latest_price, 0) : "–"}</td>
                    <td className="py-2 text-right text-lg font-bold">{gross ? formatPrice(gross.latest_price, 2) : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </SidePanel>

          <SidePanel title="London fix (LBMA)" note="$ per ounce, the latest KJPL shows">
            <PriceList
              rows={LONDON_FIXES.map(([id, label]) => {
                const rate = findRate(rates, id);
                return { label, price: rate ? formatPrice(rate.latest_price, 2) : "–" };
              })}
            />
          </SidePanel>

          {aside}

          <section aria-label="World clocks" className="grid grid-cols-3 border border-[#CFC8B8] bg-[#F7F5F0] text-center md:col-span-2 xl:col-span-1">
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
