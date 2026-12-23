import React from "react";
import { BoardRate, DailyRate, changeSinceDayBefore, dayName, findRate, gstPercent, parseTime, rupees, weightRows } from "../../lib/rate-board";
import { Change } from "./Change";
import { SectionTitle } from "./Section";
import { WeekChart } from "./WeekChart";

const METALS = [
  { title: "Gold 22K", id: "rate_22k", weights: [["1 gram", 1], ["8 grams (1 sovereign)", 8], ["10 grams", 10]] },
  { title: "Silver", id: "rate_silver", weights: [["1 gram", 1], ["1 kg", 1000]] },
] satisfies Array<{ title: string; id: string; weights: Array<[string, number]> }>;

const num = "py-3 pl-2 text-right sm:pl-4";

/** The jewellery rate for the weights people buy, against the day before. */
export function TodayRates({ rates, daily, now }: { rates: BoardRate[]; daily: Record<string, DailyRate[]>; now: number }) {
  const gold = findRate(rates, "rate_22k");
  const published = parseTime(gold?.source_published_at);
  if (!gold || published === null) return null;
  const change = changeSinceDayBefore(gold, daily.rate_22k ?? []);
  const day = dayName(new Date(published).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now);

  return (
    <section aria-labelledby="weights-title" className="grid gap-x-16 gap-y-14 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div>
        <SectionTitle id="weights-title">Price by weight</SectionTitle>
        <table className="w-full tabular-nums sm:text-lg">
          <caption className="sr-only">Gold and silver by weight: the day before, the current rate, the change, and the price with GST</caption>
          <thead>
            <tr className="border-b-2 border-maroon text-sm text-muted sm:text-base">
              <th scope="col" className="py-2.5 pr-2 text-left font-medium">Weight</th>
              <th scope="col" className={`${num} hidden font-medium sm:table-cell`}>{change ? dayName(change.date, now) : "Day before"}</th>
              <th scope="col" className={`${num} font-medium`}>{day}</th>
              <th scope="col" className={`${num} font-medium`}>Change</th>
              <th scope="col" className="hidden py-3 pl-2 text-right font-medium sm:table-cell sm:pl-4">With {gstPercent(gold, findRate(rates, "rate_22k_gst"))} GST</th>
            </tr>
          </thead>
          {METALS.map(({ title, id, weights }) => {
            const rate = findRate(rates, id);
            if (!rate) return null;
            const moved = changeSinceDayBefore(rate, daily[id] ?? []);
            return (
              <tbody key={id}>
                <tr>
                  <th scope="rowgroup" colSpan={5} className="pb-2 pt-6 text-left font-display text-base font-bold tracking-tight text-maroon">{title}</th>
                </tr>
                {weightRows(rate, findRate(rates, `${id}_gst`), moved?.amount ?? null, weights).map((row) => (
                  <tr key={row.label} className="border-t border-line">
                    <th scope="row" className="py-3 pr-2 text-left font-medium sm:whitespace-nowrap">
                      {row.label}
                      {row.withGst === null ? null : <span className="block text-sm font-normal text-muted sm:hidden">{rupees(row.withGst)} with GST</span>}
                    </th>
                    <td className={`${num} hidden text-muted sm:table-cell`}>{row.before === null ? "–" : rupees(row.before)}</td>
                    <td className={`${num} font-bold`}>{rupees(row.price)}</td>
                    <td className={num}>{row.change === null ? "–" : <Change amount={row.change} />}</td>
                    <td className="hidden py-3 pl-2 text-right sm:table-cell sm:pl-4">{row.withGst === null ? "–" : rupees(row.withGst)}</td>
                  </tr>
                ))}
              </tbody>
            );
          })}
        </table>
        <p className="mt-4 text-sm text-muted">The change compares prices before GST. 22K is also marked 916 and is used for most jewellery.</p>
      </div>
      <WeekChart days={daily.rate_22k ?? []} now={now} />
    </section>
  );
}
