import { neon } from "@neondatabase/serverless";
import { type BoardRate, type DailyRate, type NewsStory, grtRows, otherStories, silverStories } from "../rate-board";
import archive from "./archive.json";
import { type Model, type Series, type Stories, TROY_OUNCE_GRAMS, train } from "./estimate";
import { PUBLIC_IDS } from "./ids";
import { setting } from "./runtime";

/*
 * Everything the page shows apart from the moving prices, read from the database in one go and kept as one copy.
 * On Cloudflare a timer makes it after each collection and visitors only ever read the copy, so no visit reaches the
 * database and it can sleep. Supplier names are left behind here.
 */

export interface Snapshot {
  at: number;
  board: BoardRate[];
  /** When a gold or silver market price last changed. Older copies have none. */
  movedAt?: number | null;
  daily: { rate_22k: DailyRate[]; rate_silver: DailyRate[] };
  grt: { rows: Array<{ label: string; price: number }>; checkedAt: number } | null;
  model: Model;
  news: { stories: NewsStory[]; silver?: NewsStory[]; other?: NewsStory[]; publishedAt: number[]; collectedAt: string | null };
}

const DAY = 24 * 60 * 60_000;
const DAILY_RATES = 320; // a year without Sundays
const SILVER_STORIES = 12;
const OTHER_STORIES = 6;

type Row = Record<string, unknown>;
const iso = (value: unknown) => (value === null || value === undefined ? null : new Date(value as string).toISOString());
const ms = (value: unknown) => new Date(value as string).getTime();

/** Rates from the archive, then the database from where the archive ends. */
function join(past: Series, saved: Series, gap = 0): Series {
  const end = (past.at(-1)?.[0] ?? 0) + gap;
  return [...past, ...saved.filter(([time]) => time > end)];
}

/** The world price in rupees per gram from each saved pair of gold and dollar prices. */
function worldPrices(rows: Row[]): Series {
  const prices: Series = [];
  let dollar = 0;
  for (const row of rows) {
    if (row.product_id === "KJPL_SPOT_USDINR") dollar = Number(row.price);
    else if (row.product_id === "KJPL_SPOT_GOLD_USD" && dollar > 0) prices.push([ms(row.observed_at), (Number(row.price) * dollar) / TROY_OUNCE_GRAMS]);
  }
  return prices;
}

/** The Indian price of a 1 kg bar, in rupees per gram. */
const barPrices = (rows: Row[]): Series => rows.filter((r) => r.product_id === "GOLD_1KG_9999").map((r) => [ms(r.observed_at), Number(r.price)]);

export async function buildSnapshot(now = Date.now()): Promise<Snapshot> {
  // The Python side writes the address as postgresql+psycopg://
  const address = setting("DATABASE_URL")?.replace(/^postgres(ql)?(\+\w+)?:/, "postgresql:");
  if (!address) throw new Error("DATABASE_URL is not set");
  const sql = neon(address);
  // One read-only round trip
  const [latest, ranges, daily, rates, spots, stories, collected, labels, moved] = await sql.transaction(
    [
      sql`select r.product_id, r.city_code, r.provider_id, r.latest_price, r.buy_price, r.source_published_at, r.last_collected_at, r.last_verified_at
          from bullion_latest_rates r join bullion_products p using (product_id)
          where r.validation_status in ('VALID', 'SUSPECT') and p.is_active`,
      sql`select product_id, city_code, max(price) high, min(price) low, count(*) checks from bullion_rate_observations
          where provider_id = 'kjpl' and validation_status = 'VALID'
            and observed_at >= date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'
          group by 1, 2`,
      sql`select distinct on (product_id, (source_published_at at time zone 'Asia/Kolkata')::date)
            product_id, (source_published_at at time zone 'Asia/Kolkata')::date::text as day, price
          from bullion_rate_observations
          where product_id in ('MJDTA_GOLD_22K', 'MJDTA_SILVER') and validation_status = 'VALID' and source_published_at >= now() - interval '370 days'
          order by product_id, (source_published_at at time zone 'Asia/Kolkata')::date desc, source_published_at desc, observed_at desc`,
      // One rate for each publication: the newest correction. A Sunday check that only repeats Saturday's rate is left out.
      sql`select source_published_at as at, (array_agg(coalesce(nullif(o.normalized_price_per_gram, 0), o.price) order by o.revision_number desc, o.observed_at desc, o.id desc))[1] as rate
          from bullion_rate_observations o join bullion_products p using (product_id)
          where product_id in ('MJDTA_GOLD_22K', 'MJDTA_GOLD_24K') and o.city_code = 'CHENNAI' and o.source_product_id = 'MJDTA_GOLD'
            and o.validation_status = 'VALID' and p.purity in (0.9160, 0.9990) and p.unit = '1g' and p.rate_type = 'MJDTA_BENCHMARK'
            and o.unit = '1g' and o.rate_type = 'MJDTA_BENCHMARK' and source_published_at is not null
          group by source_published_at
          having not (extract(dow from (array_agg(o.observed_at order by o.revision_number, o.observed_at, o.id))[1] at time zone 'Asia/Kolkata') = 0
            and extract(dow from source_published_at at time zone 'Asia/Kolkata') <> 0)
          order by 1`,
      sql`select product_id, price, observed_at from bullion_rate_observations
          where product_id in ('KJPL_SPOT_GOLD_USD', 'KJPL_SPOT_USDINR', 'GOLD_1KG_9999') and validation_status = 'VALID'
          order by observed_at, product_id desc`,
      sql`select a.title, a.url, a.source, a.published_at, a.story_cluster_id, l.gold_impact, l.is_price_report, l.confidence
          from news_articles a left join lateral (
            select gold_impact, is_price_report, confidence from news_labels where story_cluster_id = a.story_cluster_id
            order by label_created_at desc, id desc limit 1) l on true
          where a.published_at >= now() - interval '24 hours' and a.published_at <= now()
          order by a.published_at desc`,
      sql`select max(completed_at) as at from news_collection_runs where status <> 'FAILED'`,
      sql`select min(a.first_seen_at) as at, bool_or(l.gold_impact = 'BULLISH') as up, bool_or(l.gold_impact = 'BEARISH') as down
          from news_labels l join news_articles a using (story_cluster_id)
          where l.model_name = 'deterministic_rules_v2' and a.first_seen_at is not null and not l.is_price_report
          group by l.story_cluster_id order by 1`,
      // A price is only written down when it differs from the one before
      sql`select max(observed_at) as at from bullion_rate_observations
          where product_id in ('KJPL_SPOT_GOLD_USD', 'KJPL_SPOT_SILVER_USD', 'KJPL_GOLDDEC_INR_10G', 'KJPL_SILVERDEC_INR_1KG') and validation_status = 'VALID'`,
    ],
    { readOnly: true }
  );

  const range = new Map(ranges.map((r) => [`${r.city_code}/${r.product_id}`, r]));
  const board = latest.flatMap((r): BoardRate[] => {
    const id = PUBLIC_IDS[r.product_id as string];
    if (r.provider_id !== "kjpl" || !id) return [];
    const today = range.get(`${r.city_code}/${r.product_id}`);
    return [{
      product_id: id,
      city_code: r.city_code as string,
      latest_price: Number(r.latest_price),
      buy_price: r.buy_price === null ? null : Number(r.buy_price),
      source_published_at: iso(r.source_published_at),
      last_collected_at: iso(r.last_collected_at),
      checked_at: iso(r.last_verified_at ?? r.last_collected_at),
      ...(today ? { day_high: Number(today.high), day_low: Number(today.low), day_checks: Number(today.checks) } : {}),
    }];
  });

  // The archive, then the database. Up to November the 22K rate was saved under a 24K name, so gold comes from the series the estimate uses.
  const past = archive as unknown as { rates: Series; silver: Array<[string, number]>; prices: Series; stories: Stories };
  const goldRates = join(past.rates, rates.map((r): [number, number] => [ms(r.at), Number(r.rate)]), 60_000);
  const goldDays = goldRates.map(([time, rate]): [string, number] => [new Date(time).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), rate]);
  const days = (product: string, before: Array<[string, number]>): DailyRate[] => {
    const byDay = new Map(before);
    for (const r of daily) if (r.product_id === product) byDay.set(r.day as string, Number(r.price));
    return [...byDay].map(([date, rate]) => ({ date, rate })).sort((a, b) => b.date.localeCompare(a.date)).slice(0, DAILY_RATES);
  };

  const grt = latest.filter((r) => r.provider_id === "grt");
  const rows = grtRows(grt.map((r) => ({ canonical_product_id: r.product_id as string, price_per_gram: Number(r.latest_price), observed_at: "" })));

  // One paper for each story, the surest reading first and then the newest
  const sure: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 };
  const chosen = new Map<string, Row>();
  for (const story of stories) {
    if (story.is_price_report || (story.gold_impact !== "BULLISH" && story.gold_impact !== "BEARISH")) continue;
    const shown = chosen.get(story.story_cluster_id as string);
    if (!shown || (sure[story.confidence as string] ?? 2) < (sure[shown.confidence as string] ?? 2)) chosen.set(story.story_cluster_id as string, story);
  }

  // For silver, any story that names it, one paper for each
  const asStory = (s: Row): NewsStory => ({ title: s.title as string, url: s.url as string, source: s.source as string, published_at: iso(s.published_at)!, directional_implication: s.gold_impact as string });
  const newestOfEach = new Map([...stories].reverse().filter((s) => !s.is_price_report).map((s) => [s.story_cluster_id, asStory(s)]));

  const unsorted = (s: NewsStory): NewsStory => ({ ...s, directional_implication: "" });

  const allStories: Stories = [
    ...past.stories.map(([minute, impact]): [number, number] => [minute * 60_000, impact]),
    ...labels.map((l): [number, number] => [ms(l.at), l.up === l.down ? 0 : l.up ? 1 : -1]),
  ];
  return {
    at: now,
    board,
    movedAt: moved[0]?.at ? ms(moved[0].at) : null,
    daily: { rate_22k: days("MJDTA_GOLD_22K", goldDays), rate_silver: days("MJDTA_SILVER", past.silver) },
    grt: rows.length > 0 ? { rows, checkedAt: Math.max(...grt.map((r) => ms(r.last_verified_at ?? r.last_collected_at))) } : null,
    model: train(
      goldRates,
      join(past.prices, worldPrices(spots)),
      allStories,
      now,
      barPrices(spots)
    ),
    news: {
      stories: [...chosen.values()].map(asStory),
      silver: silverStories([...newestOfEach.values()]).slice(0, SILVER_STORIES).map(unsorted),
      other: otherStories([...newestOfEach].filter(([cluster]) => !chosen.has(cluster as string)).map(([, s]) => s)).slice(0, OTHER_STORIES).map(unsorted),
      publishedAt: stories.map((s) => ms(s.published_at)).filter((t) => now - t < DAY),
      collectedAt: iso(collected[0]?.at),
    },
  };
}
