import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { setting } from "./runtime.ts";

/*
 * Keeps the website's API for the website. It raises the effort needed to copy the prices in bulk; nothing can fully stop
 * someone copying what a public page shows. For more, put a bot filter such as Cloudflare's in front when hosting.
 */

export const COOKIE = "vmd_pass";
export const PASS_SECONDS = 12 * 60 * 60;

const MOST_KEPT = 20_000;

const shared = globalThis as { vmdSecret?: string; vmdHits?: Map<string, { count: number; until: number }> };
// Without SITE_SECRET a new one is made at each start; open pages then renew their pass by themselves.
// Cloudflare runs many copies of the site at once, so there it must be set or a pass from one copy fails in another.
const secret = () => (shared.vmdSecret ??= setting("SITE_SECRET") || randomBytes(32).toString("hex"));
const hits = () => (shared.vmdHits ??= new Map());

const sign = (text: string, agent: string) => createHmac("sha256", secret()).update(`${text}|${agent}`).digest("base64url");

/** A signed pass that works for 12 hours and only in the browser it was given to. */
export function makePass(agent: string, now = Date.now()): string {
  const body = `${Math.floor(now / 1000) + PASS_SECONDS}.${randomBytes(9).toString("base64url")}`;
  return `${body}.${sign(body, agent)}`;
}

export function isPass(pass: string | undefined, agent: string, now = Date.now()): boolean {
  const match = /^(\d+)\.([\w-]+)\.([\w-]+)$/.exec(pass ?? "");
  if (!match || Number(match[1]) * 1000 < now) return false;
  const [given, wanted] = [Buffer.from(match[3]), Buffer.from(sign(`${match[1]}.${match[2]}`, agent))];
  return given.length === wanted.length && timingSafeEqual(given, wanted);
}

/** True when a request comes from a page of this site, going by the headers browsers set themselves. */
export function isFromThisSite(headers: Headers): boolean {
  const site = headers.get("sec-fetch-site");
  if (site) return site === "same-origin";
  // Browsers leave that header out on plain http, such as the phone address on a home network
  try {
    return new URL(headers.get("referer") ?? "").host === headers.get("host");
  } catch {
    return false;
  }
}

/** The address limits go by. A home gets a whole block of IPv6 addresses, so those count as one. */
export function networkOf(address: string): string {
  if (!address.includes(":") || address.includes(".")) return address;
  const [head, tail] = address.toLowerCase().split("::");
  const start = head ? head.split(":") : [];
  const end = tail ? tail.split(":") : [];
  const all = tail === undefined ? start : [...start, ...Array(Math.max(8 - start.length - end.length, 0)).fill("0"), ...end];
  return `${all.slice(0, 4).map((part) => part.replace(/^0+(?=.)/, "")).join(":")}::`;
}

/** Counts a request. False once `key` has made more than `limit` in the current minute. */
export function isWithinLimit(key: string, limit: number, now = Date.now()): boolean {
  const all = hits();
  if (all.size > MOST_KEPT) {
    for (const [k, v] of all) if (v.until < now) all.delete(k);
    // A flood of new addresses within one minute: start over rather than go through all of them on every request
    if (all.size > MOST_KEPT) all.clear();
  }
  const seen = all.get(key);
  if (!seen || seen.until < now) {
    all.set(key, { count: 1, until: now + 60_000 });
    return true;
  }
  seen.count += 1;
  return seen.count <= limit;
}
