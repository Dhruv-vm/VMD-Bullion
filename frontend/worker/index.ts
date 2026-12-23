import handler from "vinext/server/fetch-handler";
import { GUARDED, judge } from "../lib/server/gate";
import { type Host, setHost } from "../lib/server/runtime";
import { getLive, getSite, saveSnapshot } from "../lib/server/site-data";

/*
 * Where the site starts on Cloudflare. The free plan allows 10 ms of computing for a request, so the page's price checks
 * are answered here without Next.js, and a page that was just built is given to everyone who opens it in the next moments.
 */

/** The page is the same for every visitor: only the pass differs, and that is a header. */
const PAGE_MS = 10_000;
let page: { html: ArrayBuffer; headers: Headers; at: number } | null = null;

const API: Record<string, () => Promise<unknown>> = { "/api/site": getSite, "/api/site/live": getLive };
const API_HEADERS = { "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex", "X-Content-Type-Options": "nosniff", "Strict-Transport-Security": "max-age=31536000", "Cross-Origin-Resource-Policy": "same-origin" };

/** A plain visit to the page, with or without the day that shared links carry. */
const isPlainVisit = (request: Request, url: URL) =>
  request.method === "GET" && url.pathname === "/" && /^(\?d=\d{4}-\d{2}-\d{2})?$/.test(url.search) && !request.headers.has("rsc");

const worker = {
  async fetch(request: Request, env: Host, ctx: ExecutionContext): Promise<Response> {
    setHost(env);
    const url = new URL(request.url);
    const { pathname } = url;
    const isHttps = url.protocol === "https:";
    if (!isHttps && request.headers.has("cf-ray")) return Response.redirect(url.href.replace(/^http:/, "https:"), 301);
    const isRenewal = request.method === "POST" && pathname === "/api/session";
    if (request.method !== "GET" && request.method !== "HEAD" && !isRenewal) return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });

    // Next.js reads /%61pi as /api, but the checks below would not. No address on this site needs such letters.
    if (pathname.includes("%")) return handler.fetch(new Request(new URL("/not-found", url), request), env, ctx);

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
      const { success } = (await (isApi ? env.API_LIMIT : env.PAGE_LIMIT)?.limit({ key: request.headers.get("cf-connecting-ip") ?? "unknown" })) ?? { success: true };
      if (!success) return Response.json({ error: "Too many requests" }, { status: 429, headers: { "Cache-Control": "no-store", "Retry-After": "60" } });
    }

    if (isRenewal) return new Response(null, { status: 204, headers: { ...API_HEADERS, ...(cookie ? { "Set-Cookie": cookie } : {}) } });
    if (API[pathname]) return Response.json(await API[pathname](), { headers: API_HEADERS });

    const isPlain = isPlainVisit(request, url);
    if (isPlain && page && Date.now() - page.at < PAGE_MS) {
      const headers = new Headers(page.headers);
      if (cookie) headers.append("Set-Cookie", cookie);
      return new Response(page.html, { headers });
    }
    const built = await handler.fetch(request, env, ctx);
    if (isPlain && built.status === 200) {
      // Without the pass, which belongs to one visitor
      const headers = new Headers(built.headers);
      headers.delete("Set-Cookie");
      const [now, later] = built.body?.tee() ?? [null, null];
      ctx.waitUntil(new Response(later).arrayBuffer().then((html) => void (page = { html, headers, at: Date.now() })));
      const mine = new Headers(headers);
      if (cookie) mine.append("Set-Cookie", cookie);
      return new Response(now, { headers: mine });
    }
    if (!cookie) return built;
    const answer = new Response(built.body, built);
    answer.headers.append("Set-Cookie", cookie);
    return answer;
  },

  /** After each collection: makes the copy every visitor reads. The times are in wrangler.jsonc. */
  async scheduled(_event: unknown, env: Host): Promise<void> {
    setHost(env);
    const { board, news } = await saveSnapshot();
    console.log(`Saved ${board.length} prices and ${news.stories.length} stories.`);
  },
};

export default worker;
