import React from "react";
import { dayAndTime, dayName, formatPrice, parseTime } from "../../lib/rate-board";
import type { NextRate } from "../../lib/site";
import { BigPrice } from "./BigPrice";
import { SectionTitle } from "./Section";

/** Enough to see how good the guesses are. The facts below cover all of them. */
const DAYS_SHOWN = 5;

const formatRupees = (value: number) => `₹${formatPrice(value, 0)}`;

/** Which way the guess points, or "same" when it is too close to call. */
function direction(estimate: number, current: number): "higher" | "lower" | "same" {
  const change = Math.round(estimate - current);
  return Math.abs(change) < 10 ? "same" : change > 0 ? "higher" : "lower";
}

/** The reason in one or two sentences. Says the rate follows the world price only when the guess agrees with it. */
function reason(pct: number | null, way: ReturnType<typeof direction>): string {
  if (pct === null) return "It comes from the world gold price, which our rate usually follows.";
  if (Math.abs(pct) < 0.05) return "World gold has hardly moved in rupees since the last rate.";
  const moved = `World gold has ${pct > 0 ? "gone up" : "gone down"} ${Math.abs(pct).toFixed(1)}% in rupees since the last rate.`;
  return (pct > 0 ? "higher" : "lower") === way ? `${moved} Our rate usually follows.` : moved;
}

/** The likely range as a bar, with the current rate and the guess marked on it. */
function LikelyRange({ low, high, estimate, current }: { low: number; high: number; estimate: number; current: number }) {
  // Room for the current rate even when it falls outside the likely range
  const [from, to] = [Math.min(low, current), Math.max(high, current)];
  const at = (value: number) => `${((value - from) / (to - from)) * 100}%`;
  return (
    <div className="mt-8">
      <p className="font-medium">Most likely between {formatRupees(low)} and {formatRupees(high)}</p>
      <div className="relative mt-5 h-4 bg-maroon/10" aria-hidden="true">
        <span className="absolute inset-y-0 bg-focus" style={{ left: at(low), width: `${((high - low) / (to - from)) * 100}%` }} />
        <span className="absolute -inset-y-2 w-1 -translate-x-1/2 bg-ink/45" style={{ left: at(current) }} />
        <span className="absolute -inset-y-2 w-1.5 -translate-x-1/2 bg-maroon" style={{ left: at(estimate) }} />
      </div>
      <p className="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted" aria-hidden="true">
        <span className="flex items-center gap-2"><span className="h-4 w-1.5 bg-maroon" />Our guess</span>
        <span className="flex items-center gap-2"><span className="h-4 w-1 bg-ink/45" />The rate now</span>
      </p>
    </div>
  );
}

function Fact({ value, children }: { value: string; children: React.ReactNode }) {
  return (
    <div className="border-t-2 border-maroon pt-4">
      <dt className="font-display text-2xl font-bold tracking-tight text-maroon">{value}</dt>
      <dd className="mt-1.5 max-w-[34ch]">{children}</dd>
    </div>
  );
}

export function NextRatePanel({ data, now }: { data: NextRate | null; now: number }) {
  const record = data?.all_tests;
  const way = data?.estimate && data.current_rate ? direction(data.estimate, data.current_rate) : null;
  return (
    <section aria-labelledby="next-title" className="panel">
      <SectionTitle id="next-title" note="A computer’s guess from live gold prices and the day’s news. It can be wrong, so don’t buy or sell because of it.">
        What could the next 22K rate be?
      </SectionTitle>
      <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div>
          {data ? null : (
            <p className="text-muted" role="status">
              The guess isn&rsquo;t ready yet. Trying again by itself.
            </p>
          )}
          {data?.status === "COLLECTING" ? <p>It needs {data.required_rows} past rates to learn from and has {data.training_rows} so far.</p> : null}
          {data?.status === "SUNDAY" ? (
            <>
              <p className="font-display text-3xl font-bold leading-tight tracking-tight text-maroon">No guess on Sundays</p>
              <p className="mt-4 max-w-[48ch] text-lg">
                No new rate comes out today{data.current_rate ? <>, so it stays <strong>{formatRupees(data.current_rate)}</strong> for 1 gram</> : null}. The next guess is on Monday morning.
              </p>
            </>
          ) : null}
          {data?.status === "WORLD_PRICE_TOO_OLD" ? (
            <p>
              No guess right now, because the world gold market is closed. Its last price is from {dayAndTime(parseTime(data.world_price_at), now)}. The
              guess comes back when the market opens.
            </p>
          ) : null}

          {way && data?.estimate && data.current_rate && data.likely_low && data.likely_high ? (
            <>
              <p className="font-display text-5xl font-bold leading-none tracking-[-0.03em] text-maroon sm:text-6xl"><BigPrice text={formatRupees(data.estimate)} /></p>
              <p className="mt-4 text-lg font-medium">
                {way === "same"
                  ? `for 1 gram, about the same as the rate now (${formatRupees(data.current_rate)})`
                  : `for 1 gram, ${formatRupees(Math.abs(Math.round(data.estimate - data.current_rate)))} ${way} than the rate now (${formatRupees(data.current_rate)})`}
              </p>
              <p className="mt-3 max-w-[48ch]">{reason(data.world_change_pct, way)}</p>
              {data.news_push === null ? null : <p className="mt-1.5 max-w-[48ch]">{data.news_push === 0 ? "The day’s news didn’t move the guess." : `The day’s news moved the guess ${data.news_push > 0 ? "up" : "down"} by ${formatRupees(Math.abs(data.news_push))}.`}</p>}
              <LikelyRange low={data.likely_low} high={data.likely_high} estimate={data.estimate} current={data.current_rate} />
              <p className="mt-5 text-sm text-muted">Before GST. World price from {dayAndTime(parseTime(data.world_price_at), now)}.</p>
            </>
          ) : null}
        </div>

        {data && data.days.length > 0 ? (
          <div>
            <h3 className="font-display text-base font-bold tracking-tight text-maroon">How close was it on past days?</h3>
            <table className="mt-3 w-full text-left tabular-nums">
              <thead className="text-sm text-muted">
                <tr className="border-b-2 border-maroon">
                  <th scope="col" className="py-2 pr-2 font-medium">Day</th>
                  <th scope="col" className="py-2 pr-2 text-right font-medium sm:pr-4">Real rate</th>
                  <th scope="col" className="py-2 pr-2 text-right font-medium sm:pr-4">Guess</th>
                  <th scope="col" className="py-2 text-right font-medium">Off by</th>
                </tr>
              </thead>
              <tbody>
                {data.days.slice(0, DAYS_SHOWN).map((day) => (
                  <tr key={day.date} className="border-b border-maroon/15">
                    <th scope="row" className="whitespace-nowrap py-2.5 pr-2 font-medium">{dayName(day.date, now)}</th>
                    <td className="py-2.5 pr-2 text-right font-bold sm:pr-4">{formatRupees(day.rate)}</td>
                    <td className="py-2.5 pr-2 text-right sm:pr-4">{day.estimate === null ? "–" : formatRupees(day.estimate)}</td>
                    <td className="py-2.5 text-right">{day.estimate === null ? "–" : formatRupees(Math.abs(day.rate - day.estimate))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      {data && record ? (
        <div className="mt-14">
          <h3 className="font-display text-base font-bold tracking-tight text-maroon">Can you trust it?</h3>
          <dl className="mt-5 grid gap-x-10 gap-y-8 md:grid-cols-2">
            <Fact value={`${formatRupees(Math.round(record.average_error))} off`}>
              is the usual miss for 1 gram, over the last {record.tests} rates. Saying &ldquo;no change&rdquo; every day misses by {formatRupees(Math.round(record.average_error_if_unchanged))}.
            </Fact>
            <Fact value={`${record.direction_right} out of ${record.direction_tests}`}>
              times it was right about the rate going up or down.
            </Fact>
          </dl>
        </div>
      ) : null}
    </section>
  );
}
