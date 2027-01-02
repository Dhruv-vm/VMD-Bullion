"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  BoardRate,
  BoardRow,
  Metal,
  buildBoardGroups,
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
import { SectionTitle, focusRing } from "./Section";
import { PriceList, SidePanel } from "./SidePanel";

interface LiveRateBoardProps {
  metal: Metal;
  rates: BoardRate[];
  /** The server's time, to start the clocks from. */
  now: number;
  /** Shops' own rates, or null when there are none. */
  shops: React.ReactNode;
}

const LONDON_FIXES: Array<[string, string]> = [
  ["london_gold_am", "Gold, morning"],
  ["london_gold_pm", "Gold, afternoon"],
  ["london_silver", "Silver"],
];

const cell = "py-3 pl-2 text-right sm:pl-4";

function Price({ value, decimals, move, old, size = "text-lg sm:text-2xl", tone = "text-ink", fromLeft = false }: { value: number; decimals: number; move?: "up" | "down"; old?: boolean; size?: string; tone?: string; fromLeft?: boolean }) {
  // Coloured the instant it changes, then fades back when the flash ends
  const color = move === "up" ? "bg-up text-white" : move === "down" ? "bg-down text-white" : old ? "text-muted" : tone;
  return (
    <span className={`${fromLeft ? "-ml-1.5 flex-row-reverse" : "-mr-1.5"} inline-flex items-center justify-end gap-1.5 whitespace-nowrap px-1.5 py-1 font-bold tabular-nums ${size} ${move ? "" : "transition-colors duration-500 motion-reduce:transition-none"} ${color}`}>
      {/* The arrow keeps its space, so prices don't shift when they flash */}
      <svg viewBox="0 0 10 8" className={`h-2 w-2.5 shrink-0 ${move === "down" ? "rotate-180" : ""} ${move ? "" : "invisible"}`} fill="currentColor" aria-hidden="true">
        <path d="M5 0 10 8H0z" />
      </svg>
      {formatPrice(value, decimals)}
    </span>
  );
}

/** The day's low and high, with a marker for where the price is now. */
function DayRange({ rate, range, onDark = false }: { rate: BoardRate; range: { high: string; low: string }; onDark?: boolean }) {
  return (
    <div className="tabular-nums">
      <div className={`relative h-1.5 ${onDark ? "bg-ivory/25" : "bg-line"}`} aria-hidden="true">
        <span className={`absolute -top-1 h-3.5 w-1.5 -translate-x-1/2 ${onDark ? "bg-gold" : "bg-maroon"}`} style={{ left: `${rangePosition(rate)}%` }} />
      </div>
      <div className={`mt-2 flex justify-between gap-3 text-sm ${onDark ? "text-ivory" : "text-muted"}`}>
        <span><span className="sr-only">Low </span>{range.low}</span>
        <span><span className="sr-only">High </span>{range.high}</span>
      </div>
    </div>
  );
}

/** On a phone or tablet, one part at a time. A computer has room for all of them. */
const PARTS = [
  { id: "world", label: "World" },
  { id: "india", label: "India" },
  { id: "shops", label: "Shops" },
] as const;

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

export function LiveRateBoard({ metal, rates, now: serverNow, shops }: LiveRateBoardProps) {
  const [now, setNow] = useState(serverNow);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const groups = useMemo(() => buildBoardGroups(rates, metal), [rates, metal]);
  const newest = useMemo(() => newestCheck(rates), [rates]);
  const moves = useMoves(rates);

  const [wanted, setPart] = useState<(typeof PARTS)[number]["id"]>("world");
  const parts = PARTS.filter((p) => p.id !== "shops" || shops);
  const part = parts.some((p) => p.id === wanted) ? wanted : "world";
  const onlyIn = (id: typeof part) => (part === id ? "" : "max-lg:hidden");
  const [world, ...inRupees] = groups;
  // When all the old prices are from one check, it is said once instead of under each
  const oldChecks = new Set(inRupees.flatMap((g) => g.rows).flatMap(({ rate }) => (rate && isOutOfDate(rate, newest) ? [dayAndTime(parseTime(rate.last_collected_at), now)] : [])));
  const oldCheck = oldChecks.size === 1 ? [...oldChecks][0] : null;

  const renderWorld = ({ key, title, unit, decimals, rate }: BoardRow, place: number) => {
    const isMain = place === 0;
    const old = rate ? isOutOfDate(rate, newest) : false;
    const range = old ? null : dayRange(rate, decimals);
    const move = rate ? moves[rateKey(rate)] : undefined;
    return (
      <div key={key} className={isMain ? "bar-pattern-soft col-span-2 bg-maroon p-5 text-ivory" : "bg-ivory p-4"}>
        <dt className={isMain ? "" : "text-sm text-muted"}>{title}, {unit}</dt>
        <dd className="mt-1">
          {rate ? <Price value={rate.latest_price} decimals={decimals} move={move?.sell} old={old && !isMain} fromLeft tone={isMain ? "text-metal" : "text-maroon"} size={isMain ? "font-display text-[clamp(1.9rem,11vw,3.25rem)] leading-tight tracking-tight" : "font-display text-[clamp(1.1rem,6vw,1.6rem)] leading-tight tracking-tight"} /> : "No rate yet"}
          {rate?.buy_price ? <span className={`mt-1 block text-sm tabular-nums ${isMain ? "" : "text-muted"}`}>Buying {formatPrice(rate.buy_price, decimals)}</span> : null}
          {rate && old ? <span className={`mt-1 block text-sm font-medium ${isMain ? "" : "text-down"}`}>Old price, from {dayAndTime(parseTime(rate.last_collected_at), now)}</span> : null}
          {rate && range ? <span className="mt-3 block"><DayRange rate={rate} range={range} onDark={isMain} /></span> : null}
        </dd>
      </div>
    );
  };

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
          {rate && old ? <span className={`block text-sm font-medium text-down ${oldCheck ? "max-lg:hidden" : ""}`}>Old price, from {dayAndTime(parseTime(rate.last_collected_at), now)}</span> : null}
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
    <section aria-labelledby="live-title" className="panel">
      <SectionTitle id="live-title" note={<>What traders pay for gold and silver right now. For jewellery, use the {metal === "gold" ? "22K" : "silver"} rate above.</>}>
        Live market prices
      </SectionTitle>
      <div role="group" aria-label="Which prices to show" className="mb-5 flex border-2 border-maroon lg:hidden">
        {parts.map(({ id, label }) => (
          <button key={id} type="button" aria-pressed={id === part} onClick={() => setPart(id)} className={`min-h-12 flex-1 font-semibold ${focusRing} ${id === part ? "bg-maroon text-ivory" : "text-maroon hover:bg-maroon/10"}`}>{label}</button>
        ))}
      </div>
      <dl className={`mb-10 grid grid-cols-2 gap-2.5 lg:hidden ${onlyIn("world")}`}>{world.rows.map(renderWorld)}</dl>
      {oldCheck ? <p className={`bg-down/10 px-3.5 py-2.5 text-sm font-semibold text-down lg:hidden ${onlyIn("india")}`}>Prices in grey are old, from {oldCheck}</p> : null}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-x-16 gap-y-12 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className={onlyIn("india")}>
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
              <tbody key={group.key} className={group === world ? "max-lg:hidden" : ""}>
                <tr>
                  <th scope="rowgroup" colSpan={4} className="pb-2 pt-6 text-left font-display text-base font-bold tracking-tight text-maroon">{group.title}</th>
                </tr>
                {group.rows.map(renderRow)}
              </tbody>
            ))}
          </table>
          <p className="mt-4 max-w-[75ch] text-sm text-muted">
            Green means the price went up, red means it went down.{metal === "silver" ? " World silver in rupees is worked out from the silver and dollar prices." : ""}
          </p>
        </div>

        <div className={`grid gap-10 md:grid-cols-2 xl:grid-cols-1 ${part === "india" ? "max-lg:hidden" : ""}`}>
          <SidePanel title="London fix (LBMA)" note="$ per ounce, the latest set" className={onlyIn("world")}>
            <PriceList
              rows={LONDON_FIXES.filter(([id]) => metal === "gold" || id.includes("silver")).map(([id, label]) => {
                const rate = findRate(rates, id);
                return { label, price: rate ? formatPrice(rate.latest_price, 2) : "–" };
              })}
            />
          </SidePanel>
          {shops ? <div className={`contents ${onlyIn("shops")}`}>{shops}</div> : null}
        </div>
      </div>
    </section>
  );
}
