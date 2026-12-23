import React from "react";
import { dayAndTime, dayName, formatPrice, parseTime } from "../../lib/rate-board";
import type { NextRate } from "../../lib/site";
import { Change } from "./Change";
import { SectionTitle } from "./Section";

const formatRupees = (value: number) => `₹${formatPrice(value, 0)}`;

function changeText(estimate: number, current: number): string {
  const change = Math.round(estimate - current);
  if (Math.abs(change) < 10) return "About the same as the current rate";
  return `${formatRupees(Math.abs(change))} ${change > 0 ? "above" : "below"} the current rate`;
}

function worldText(pct: number): string {
  if (Math.abs(pct) < 0.05) return "World gold, in rupees, has hardly moved since the current rate was set.";
  return `World gold, in rupees, has ${pct > 0 ? "risen" : "fallen"} ${Math.abs(pct).toFixed(1)}% since the current rate was set.`;
}

/** The likely range as a bar, with the current rate and the estimate marked on it. */
function LikelyRange({ low, high, estimate, current }: { low: number; high: number; estimate: number; current: number }) {
  // Room for the current rate even when it falls outside the likely range
  const [from, to] = [Math.min(low, current), Math.max(high, current)];
  const at = (value: number) => `${((value - from) / (to - from)) * 100}%`;
  return (
    <div className="mt-8">
      <div className="relative h-4 bg-maroon/10" aria-hidden="true">
        <span className="absolute inset-y-0 bg-gold" style={{ left: at(low), width: `${((high - low) / (to - from)) * 100}%` }} />
        <span className="absolute -inset-y-2 w-1 -translate-x-1/2 bg-ink/45" style={{ left: at(current) }} />
        <span className="absolute -inset-y-2 w-1.5 -translate-x-1/2 bg-maroon" style={{ left: at(estimate) }} />
      </div>
      <p className="mt-4 flex justify-between gap-4 tabular-nums">
        <span>{formatRupees(low)}<span className="block text-sm text-muted">likely lowest</span></span>
        <span className="text-right">{formatRupees(high)}<span className="block text-sm text-muted">likely highest</span></span>
      </p>
      <p className="mt-3 text-sm text-muted">The dark line is the estimate, the lighter one the current rate.</p>
    </div>
  );
}

export function NextRatePanel({ data, now }: { data: NextRate | null; now: number }) {
  const accuracy = data?.all_tests;
  return (
    <section aria-labelledby="next-title">
      <SectionTitle id="next-title" note="Worked out from the world gold price, so it moves through the day. An experiment, not advice.">
        The next 22K rate, estimated
      </SectionTitle>
      <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div>
          {data ? null : (
            <p className="text-muted" role="status">
              The estimate isn&rsquo;t ready yet. Trying again by itself.
            </p>
          )}
          {data?.status === "COLLECTING" ? <p>{data.training_rows} of the {data.required_rows} past rates it needs are ready.</p> : null}
          {data?.status === "WORLD_PRICE_TOO_OLD" ? (
            <p className="text-down">
              No estimate right now: the last world gold price is from {dayAndTime(parseTime(data.world_price_at), now)}. It comes back with the next price.
            </p>
          ) : null}

          {data?.estimate && data.current_rate && data.likely_low && data.likely_high ? (
            <>
              <p className="font-display text-5xl font-bold leading-none tracking-[-0.03em] text-maroon sm:text-6xl">{formatRupees(data.estimate)}</p>
              <p className="mt-4 text-lg font-medium">
                {changeText(data.estimate, data.current_rate)} of {formatRupees(data.current_rate)}
              </p>
              <LikelyRange low={data.likely_low} high={data.likely_high} estimate={data.estimate} current={data.current_rate} />
              <p className="mt-6 max-w-[55ch] text-sm text-muted">
                {data.world_change_pct !== null ? `${worldText(data.world_change_pct)} ` : ""}
                Uses the world price from {dayAndTime(parseTime(data.world_price_at), now)}. Per gram, before GST.
              </p>
            </>
          ) : null}
        </div>

        {data && data.days.length > 0 ? (
          <div>
            <h3 className="font-display text-base font-bold tracking-tight text-maroon">Day by day</h3>
            <p className="mt-1 text-sm text-muted">
              &ldquo;Estimate&rdquo; is what this method gives using only what was known 30 minutes before that rate.
            </p>
            <table className="mt-3 w-full text-left text-sm tabular-nums sm:text-base">
              <thead className="text-sm text-muted">
                <tr className="border-b-2 border-maroon">
                  <th scope="col" className="py-2 pr-1.5 font-medium sm:pr-3">Day</th>
                  <th scope="col" className="py-2 pr-1.5 text-right font-medium sm:pr-3">22K rate</th>
                  <th scope="col" className="py-2 pr-1.5 text-right font-medium sm:pr-3">Change</th>
                  <th scope="col" className="py-2 text-right font-medium sm:pr-3">Estimate</th>
                  <th scope="col" className="hidden py-2 text-right font-medium sm:table-cell">News up / down</th>
                </tr>
              </thead>
              <tbody>
                {data.days.map((day) => (
                  <tr key={day.date} className="border-b border-maroon/15">
                    <th scope="row" className="whitespace-nowrap py-2.5 pr-1.5 font-medium sm:pr-3">{dayName(day.date, now)}</th>
                    <td className="py-2.5 pr-1.5 text-right font-bold sm:pr-3">{formatRupees(day.rate)}</td>
                    <td className="py-2.5 pr-1.5 text-right sm:pr-3"><Change amount={day.change} /></td>
                    <td className="py-2.5 text-right sm:pr-3">{day.estimate === null ? "–" : formatRupees(day.estimate)}</td>
                    <td className="hidden py-2.5 text-right sm:table-cell">
                      {day.news_up === null ? <span aria-label="No news collected">–</span> : `${day.news_up} / ${day.news_down}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      {data && accuracy ? (
        <p className="mt-10 max-w-[85ch] text-sm text-muted">
          How good is it? Tested on the last {accuracy.tests} rates, using only what was known before each one, it was{" "}
          {formatRupees(Math.round(accuracy.average_error))} off on average. Guessing &ldquo;no change&rdquo; was{" "}
          {formatRupees(Math.round(accuracy.average_error_if_unchanged))} off. It got up or down right {accuracy.direction_right} times
          out of {accuracy.direction_tests}, and it learns from every new rate.{" "}
          {data.news_tests === null
            ? null
            : data.uses_news
              ? "News is making it more accurate, so the estimate uses the news too."
              : `News has not made it more accurate so far (${data.news_tests} rates tested), so the estimate does not use it yet.`}
        </p>
      ) : null}
    </section>
  );
}
