import type { MetadataRoute } from "next";
import { findRate, parseTime } from "../lib/rate-board";
import { setting } from "../lib/server/runtime";
import { getLive } from "../lib/server/site-data";

export const dynamic = "force-dynamic";

/** The site is one page. It says when the rate last changed, so that search engines know to come back. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const site = setting("SITE_URL");
  if (!site) return [];
  const set = parseTime(findRate((await getLive()).rates, "rate_22k")?.source_published_at);
  return [{ url: new URL("/", site).href, changeFrequency: "daily", priority: 1, ...(set === null ? {} : { lastModified: new Date(set) }) }];
}
