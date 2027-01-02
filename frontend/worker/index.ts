import handler from "vinext/server/fetch-handler";
import { type Metal, metalOf } from "../lib/rate-board";
import { GUARDED, judge } from "../lib/server/gate";
import { networkOf } from "../lib/server/guard";
import { keepPage, keptPage } from "../lib/server/kept-page";
import { countRequest } from "../lib/server/pace";
import { type Host, setHost } from "../lib/server/runtime";
import { getLive, getSite, ratesSavedAt, saveSnapshot } from "../lib/server/site-data";
import { isOpening, troublePage } from "../lib/server/trouble-page";
import { jobAt } from "../lib/timer";

/*
 * Where the site starts on Cloudflare. The free plan allows 10 ms of computing for a request, so the page's price checks
 * are answered here without Next.js, a page that was just built is given to everyone who opens it in the next moments, and
 * a copy of the Worker that has none yet reads the one the timer drew (lib/server/kept-page.ts).
 */

/** The page is the same for every visitor, one for gold and one for silver: only the pass differs, and that is a header. */
const PAGE_MS = 20_000;
/** While one visitor's request makes the page again, the others get the one before, up to this old. */
const OLD_PAGE_MS = 2 * 60_000;
const BUILDING_MS = 5_000;
const pages: Partial<Record<Metal, { html: ArrayBuffer; headers: Headers; at: number }>> = {};
/**
 * Pages kept for everyone are asked for with these headers only, never a visitor's own: Next.js copies some of them into the
 * page, so one visitor could change what the rest see. For apps that make link previews, such as WhatsApp, it puts the title
 * and picture in the head, where they look; browsers read them there too.
 */
const CLEAN_HEADERS = { Accept: "text/html", "User-Agent": "WhatsApp/2 (page kept for everyone)" };
/** Any silver link opens the silver page; the day in it changes nothing. */
const SILVER = "/?d=2027-01-01-silver";
const buildingSince: Partial<Record<Metal, number>> = {};

/** The only files made or passed on here. */
const FILES = new Set(["/robots.txt", "/sitemap.xml", "/.well-known/security.txt"]);

/** "Page not found", kept so that a program trying thousands of addresses doesn't make it thousands of times. */
const MISSING_MS = 10 * 60_000;
let missing: { html: ArrayBuffer; headers: Headers; at: number } | null = null;
/** The other addresses that Next.js answers. */
const ROUTES = new Set(["/share-card", "/robots.txt", "/sitemap.xml", "/.well-known/security.txt"]);

const API: Record<string, () => Promise<unknown>> = { "/api/site": getSite, "/api/site/live": getLive };
const API_HEADERS = { "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex", "X-Content-Type-Options": "nosniff", "Strict-Transport-Security": "max-age=31536000", "Cross-Origin-Resource-Policy": "same-origin" };

/** The page's address without what apps add to links (fbclid, utm_source, igsh): only the day of a shared link means anything. */
function pageAddress(url: URL): string {
  const day = url.searchParams.get("d") ?? "";
  return new URL(/^\d{4}-\d{2}-\d{2}(-\d{1,7})?(-silver)?$/.test(day) ? `/?d=${day}` : "/", url).href;
}

const worker = {
  /** The answer, or our own error page when there is none to give to a person. */
  async fetch(request: Request, env: Host, ctx: ExecutionContext): Promise<Response> {
    const isPage = isOpening(request);
    try {
      const answer = await worker.answer(request, env, ctx);
      if (!isPage || (answer.status < 500 && answer.status !== 429)) return answer;
      return await troublePage(env, answer.status === 429 ? "busy" : "trouble");
    } catch (error) {
      console.error("The page could not be made.", error);
      if (isPage) return troublePage(env, "trouble");
      return Response.json({ error: "Something went wrong" }, { status: 500, headers: API_HEADERS });
    }
  },

  async answer(request: Request, env: Host, ctx: ExecutionContext): Promise<Response> {
    setHost(env);
    countRequest();
    const url = new URL(request.url);
    const { pathname } = url;
    const isHttps = url.protocol === "https:";
    if (!isHttps && request.headers.has("cf-ray")) return Response.redirect(url.href.replace(/^http:/, "https:"), 301);
    const isRenewal = request.method === "POST" && pathname === "/api/session";
    if (request.method !== "GET" && request.method !== "HEAD" && !isRenewal) return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });

    // Next.js reads /%61pi as /api, but the checks below would not. No address on this site needs such letters, so it is not found.
    const isOdd = pathname.includes("%");

    // Cloudflare hands out the real files itself. What programs looking for weak spots ask for (/.env, /wp-login.php) costs no page.
    if (/^\/_(next|vinext)\//.test(pathname) || (/\.[a-z0-9]+$/i.test(pathname) && !FILES.has(pathname))) return new Response("Not found", { status: 404, headers: { "Cache-Control": "public, max-age=3600" } });

    // Wrong addresses are counted too, since each one builds a page. Files such as icons are not.
    const isFile = /\.[a-z0-9]+$/.test(pathname);
    const isApi = pathname.startsWith("/api/");
    let cookie: string | null = null;
    if (isApi || GUARDED.has(pathname)) {
      const verdict = judge(pathname, request.headers, isHttps);
      if ("refusal" in verdict) return verdict.refusal;
      cookie = verdict.cookie;
    }
    if (!isFile) {
      // Counted by Cloudflare for the whole location. The gate counts too, but only within one copy of the Worker.
      const { success } = (await (isApi ? env.API_LIMIT : env.PAGE_LIMIT)?.limit({ key: networkOf(request.headers.get("cf-connecting-ip") ?? "unknown") })) ?? { success: true };
      if (!success) return Response.json({ error: "Too many requests" }, { status: 429, headers: { "Cache-Control": "no-store", "Retry-After": "60" } });
    }

    if (isRenewal) return new Response(null, { status: 204, headers: { ...API_HEADERS, ...(cookie ? { "Set-Cookie": cookie } : {}) } });
    if (API[pathname]) return Response.json(await API[pathname](), { headers: API_HEADERS });

    if (pathname === "/") {
      const address = pageAddress(url);
      const metal = metalOf(new URL(address).searchParams.get("d") ?? undefined);
      const page = pages[metal];
      const now = Date.now();
      const isBuilding = now - (buildingSince[metal] ?? 0) < BUILDING_MS;
      const send = (body: BodyInit | null, from: Headers) => {
        const headers = new Headers(from);
        if (cookie) headers.append("Set-Cookie", cookie);
        return new Response(request.method === "HEAD" ? null : body, { headers });
      };
      if (page && now - page.at < (isBuilding ? OLD_PAGE_MS : PAGE_MS)) return send(page.html, page.headers);
      const kept = await keptPage(metal, await ratesSavedAt());
      if (kept) {
        const html = new TextEncoder().encode(kept.html).buffer as ArrayBuffer;
        pages[metal] = { html, headers: new Headers(kept.headers), at: now };
        return send(html, pages[metal].headers);
      }
      buildingSince[metal] = now;
      const fresh = await handler.fetch(new Request(address, { headers: CLEAN_HEADERS }), env, ctx);
      if (fresh.status !== 200) return fresh;
      // Without the pass, which belongs to one visitor
      const headers = new Headers(fresh.headers);
      headers.delete("Set-Cookie");
      const [mine, copy] = fresh.body?.tee() ?? [null, null];
      ctx.waitUntil(
        new Response(copy).arrayBuffer().then((html) => {
          pages[metal] = { html, headers, at: Date.now() };
          buildingSince[metal] = 0;
        })
      );
      return send(mine, headers);
    }
    if (isOdd || !ROUTES.has(pathname)) {
      if (!missing || Date.now() - missing.at > MISSING_MS) {
        const page = await handler.fetch(new Request(new URL("/not-found", url), { headers: CLEAN_HEADERS }), env, ctx);
        if (page.status >= 500) return page;
        const headers = new Headers(page.headers);
        headers.delete("Set-Cookie");
        missing = { html: await page.arrayBuffer(), headers, at: Date.now() };
      }
      return new Response(request.method === "HEAD" ? null : missing.html, { status: 404, headers: missing.headers });
    }
    const built = await handler.fetch(request, env, ctx);
    if (!cookie) return built;
    const answer = new Response(built.body, built);
    answer.headers.append("Set-Cookie", cookie);
    return answer;
  },

  /** After each collection: makes the copy every visitor reads. Day and night: draws the page (lib/timer.ts). */
  async scheduled(event: { scheduledTime?: number }, env: Host, ctx: ExecutionContext): Promise<void> {
    setHost(env);
    const job = jobAt(event.scheduledTime || Date.now());
    if (job === "nothing") return;
    let at: number;
    if (job === "copy") {
      const copy = await saveSnapshot();
      at = copy.at;
      console.log(`Saved ${copy.board.length} prices and ${copy.news.stories.length} stories.`);
    } else at = await ratesSavedAt();
    // The rates are safe by now. If a page can't be drawn, visitors get theirs the slower way.
    if (!(await getLive()).ok) return;
    for (const metal of ["gold", "silver"] as const) {
      try {
        const address = new URL(metal === "gold" ? "/" : SILVER, String(env.SITE_URL ?? "https://localhost"));
        const page = await handler.fetch(new Request(address, { headers: CLEAN_HEADERS }), env, ctx);
        const headers = new Headers(page.headers);
        headers.delete("Set-Cookie");
        if (page.status === 200) await keepPage(metal, { at: Date.now(), ratesAt: at, headers: [...headers], html: await page.text() });
      } catch (error) {
        console.error(`The ${metal} page could not be kept.`, error);
      }
    }
  },
};

export default worker;
