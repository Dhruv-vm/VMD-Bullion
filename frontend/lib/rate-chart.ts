import type { DailyRate } from "./rate-board";

const DAY = 24 * 60 * 60_000;
const WEEK_RATES = 7;

export type RangeId = "week" | "month" | "quarter" | "half" | "year";
export interface Range {
  id: RangeId;
  label: string;
}

const LONGER: Array<Range & { months: number; needs: number }> = [
  { id: "month", label: "1 month", months: 1, needs: 20 },
  { id: "quarter", label: "3 months", months: 3, needs: 75 },
  { id: "half", label: "6 months", months: 6, needs: 160 },
  { id: "year", label: "1 year", months: 12, needs: 330 },
];

const noon = (date: string) => Date.parse(`${date}T12:00:00Z`);
export const daysBetween = (from: string, to: string) => Math.round((noon(to) - noon(from)) / DAY);

/** The same day some months before, or the last day of that month when it is shorter. */
export function monthsBefore(date: string, months: number): string {
  const [year, month, day] = date.split("-").map(Number);
  const last = new Date(Date.UTC(year, month - months, 0)).getUTCDate();
  return new Date(Date.UTC(year, month - 1 - months, Math.min(day, last))).toISOString().slice(0, 10);
}

/** The views there is enough history for. Longer ones appear by themselves as rates are saved. `days` is newest first. */
export function rangesFor(days: DailyRate[]): Range[] {
  if (days.length < 2) return [];
  const span = daysBetween(days[days.length - 1].date, days[0].date);
  return [{ id: "week", label: "1 week" }, ...LONGER.filter((r) => span >= r.needs).map(({ id, label }) => ({ id, label }))];
}

/** The rates of one view, oldest first. A week is the last seven rates, so a Sunday doesn't shorten it. */
export function daysIn(range: RangeId, days: DailyRate[]): DailyRate[] {
  const longer = LONGER.find((r) => r.id === range);
  if (!longer) return days.slice(0, WEEK_RATES).reverse();
  const from = days[0] ? monthsBefore(days[0].date, longer.months) : "";
  return days.filter((d) => d.date >= from).reverse();
}

/** Round prices for the scale beside a chart, from just below the lowest rate to just above the highest. */
export function scaleFor(rates: number[], most = 4): number[] {
  const [low, high] = [Math.min(...rates), Math.max(...rates)];
  const rough = Math.max(high - low, high * 0.001) / (most - 1);
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * size).find((n) => n >= rough) ?? 10 * size;
  const first = Math.floor(low / step);
  const last = Math.max(Math.ceil(high / step), first + 1);
  return Array.from({ length: last - first + 1 }, (_, i) => Math.round((first + i) * step * 100) / 100);
}

/** How far along a chart each day sits, 0 to 1. Days without a rate keep their space. */
export function placesOf(days: DailyRate[]): number[] {
  const [first, last] = [noon(days[0].date), noon(days[days.length - 1].date)];
  return days.map((d) => (last === first ? 1 : (noon(d.date) - first) / (last - first)));
}

/** The day nearest to a place along the chart. */
export const nearest = (places: number[], at: number) => places.reduce((best, p, i) => (Math.abs(p - at) < Math.abs(places[best] - at) ? i : best), 0);

/** Where rates are missing for longer than a week: the days on either side. Drawn dashed, since nobody saved what happened between. */
export function gapsIn(days: DailyRate[]): Array<[DailyRate, DailyRate]> {
  return days.slice(1).flatMap((d, i): Array<[DailyRate, DailyRate]> => (daysBetween(days[i].date, d.date) > 7 ? [[days[i], d]] : []));
}

/** 30 Nov */
export const shortDay = (date: string) => new Date(`${date}T12:00:00+05:30`).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" });
