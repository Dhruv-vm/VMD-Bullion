import React from "react";
import { BoardRate, DailyRate, METALS as NAMES, type Metal, changeSinceDayBefore, dayName, findRate, gstPercent, parseTime, rupees, weightRows } from "../../lib/rate-board";
import { Change } from "./Change";
import { Piece } from "./Piece";
import { RateChart } from "./RateChart";
import { SectionTitle, focusRing } from "./Section";

const METALS = [
  { title: "Gold 22K", id: "rate_22k", weights: [["1 gram", 1], ["8 grams (1 sovereign)", 8], ["10 grams", 10]] },
  { title: "Silver", id: "rate_silver", weights: [["1 gram", 1], ["1 kg", 1000]] },
] satisfies Array<{ title: string; id: string; weights: Array<[string, number]> }>;

const SILVER_ONLY = [{ title: "Silver", id: "rate_silver", weights: [["1 gram", 1], ["10 grams", 10], ["100 grams", 100], ["500 grams", 500], ["1 kg", 1000]] }] satisfies typeof METALS;

/** How each weight is drawn: small ones as a coin or a small bar, growing with the weight. */
const PIECES: Record<string, Array<{ shape: "coin" | "bar"; size: number }>> = {
  rate_22k: [{ shape: "coin", size: 26 }, { shape: "coin", size: 46 }, { shape: "bar", size: 52 }],
  rate_silver: [{ shape: "bar", size: 26 }, { shape: "bar", size: 60 }],
  "silver only": [26, 34, 43, 52, 60].map((size) => ({ shape: "bar" as const, size })),
};

const num = "py-3 pl-2 text-right sm:pl-4";

/** The jewellery rate for the weights people buy, against the day before. */
export function TodayRates({ metal, rates, daily, now }: { metal: Metal; rates: BoardRate[]; daily: Record<string, DailyRate[]>; now: number }) {
  const { id: main } = NAMES[metal];
  const chosen = findRate(rates, main);
  const published = parseTime(chosen?.source_published_at);
  if (!chosen || published === null) return null;
  const change = changeSinceDayBefore(chosen, daily[main] ?? []);
  const day = dayName(new Date(published).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now);

  return (
    <section aria-labelledby="weights-title" className="grid gap-x-6 gap-y-14 lg:gap-y-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,3fr)]">
      <div className="panel">
        <SectionTitle id="weights-title" note={change ? <span className="sm:hidden">Compared with {dayName(change.date, now).replace("Yesterday", "yesterday")}.</span> : undefined}>Price by weight</SectionTitle>
        <table className="w-full tabular-nums sm:text-lg">
          <caption className="sr-only">{metal === "gold" ? "Gold and silver" : "Silver"} by weight: the day before, the current rate, the change, and the price with GST</caption>
          <thead>
            <tr className="border-b-2 border-maroon text-sm text-muted sm:text-base">
              <th scope="col" className="py-2.5 pr-2 text-left font-medium">Weight</th>
              <th scope="col" className={`${num} hidden font-medium sm:table-cell`}>{change ? dayName(change.date, now) : "Day before"}</th>
              <th scope="col" className={`${num} font-medium`}>{day}</th>
              <th scope="col" className={`${num} hidden font-medium sm:table-cell`}>Change</th>
              <th scope="col" className="hidden whitespace-nowrap py-3 pl-2 text-right font-medium sm:table-cell sm:pl-4">With {gstPercent(chosen, findRate(rates, `${main}_gst`))} GST</th>
            </tr>
          </thead>
          {(metal === "silver" ? SILVER_ONLY : METALS).map(({ title, id, weights }) => {
            const rate = findRate(rates, id);
            if (!rate) return null;
            const moved = changeSinceDayBefore(rate, daily[id] ?? []);
            return (
              <tbody key={id}>
                <tr>
                  <th scope="rowgroup" colSpan={5} className="pb-2 pt-6 text-left font-display text-base font-bold tracking-tight text-maroon">{title}</th>
                </tr>
                {weightRows(rate, findRate(rates, `${id}_gst`), moved?.amount ?? null, weights).map((row, i) => (
                  <tr key={row.label} className="border-t border-line">
                    <th scope="row" className="py-2 pr-2 text-left font-medium sm:whitespace-nowrap">
                      <span className="flex items-center gap-2.5 sm:gap-4">
                        <Piece {...PIECES[metal === "silver" ? "silver only" : id][i]} metal={id === "rate_silver" ? "silver" : "gold"} className="size-12 shrink-0 max-[21rem]:size-9" />
                        <span>
                          {row.label}
                          {row.withGst === null ? null : <span className="block text-sm font-normal text-muted sm:hidden">{rupees(row.withGst)} with GST</span>}
                        </span>
                      </span>
                    </th>
                    <td className={`${num} hidden text-muted sm:table-cell`}>{row.before === null ? "–" : rupees(row.before)}</td>
                    <td className={`${num} whitespace-nowrap font-bold`}>
                      <span className="font-display tracking-tight text-maroon">{rupees(row.price)}</span>
                      {row.change === null ? null : <span className="mt-0.5 block text-sm sm:hidden"><Change amount={row.change} /></span>}
                    </td>
                    <td className={`${num} hidden sm:table-cell`}>{row.change === null ? "–" : <Change amount={row.change} />}</td>
                    <td className="hidden py-3 pl-2 text-right sm:table-cell sm:pl-4">{row.withGst === null ? "–" : rupees(row.withGst)}</td>
                  </tr>
                ))}
              </tbody>
            );
          })}
        </table>
        <p className="mt-4 text-sm text-muted">{metal === "gold" ? "22K is the same as 916 gold." : "Jewellery marked 925 is 92.5% silver."}</p>
        <a href="#bill" className={`mt-5 inline-flex min-h-12 items-center border-2 border-maroon px-5 font-semibold text-maroon hover:bg-maroon hover:text-ivory ${focusRing}`}>Work out a jewellery bill</a>
      </div>
      <RateChart metal={metal} days={daily[main] ?? []} now={now} />
    </section>
  );
}
