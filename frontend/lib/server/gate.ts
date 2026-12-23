import { TRAP_PATH, isRefusedBot, isTrapped, trap } from "./bots";
import { COOKIE, PASS_SECONDS, isFromThisSite, isPass, isWithinLimit, makePass } from "./guard";
import { setting } from "./runtime";

/* Who may see what. Used by proxy.ts on a computer and by worker/index.ts on Cloudflare. */

// One open page asks about 13 times a minute
const PER_VISITOR = 90;
const PER_ADDRESS = 600;
const PAGES_PER_ADDRESS = 120;

/** The addresses these rules cover, apart from everything under /api/. */
export const GUARDED = new Set(["/", "/share-card", TRAP_PATH]);

/** The visitor's address. A host sets it in its own header (CLIENT_IP_HEADER, such as cf-connecting-ip on Cloudflare). */
function addressOf(headers: Headers): string {
  const name = setting("CLIENT_IP_HEADER");
  return (name && headers.get(name)) || headers.get("x-forwarded-for")?.split(",").at(-1)?.trim() || "unknown";
}

const refuse = (status: number, message: string) =>
  Response.json({ error: message }, { status, headers: { "Cache-Control": "no-store", ...(status === 429 ? { "Retry-After": "60" } : {}) } });

/** Either a refusal, or a new pass to set as a cookie when the visitor needs one. */
export type Verdict = { refusal: Response } | { cookie: string | null };

export function judge(pathname: string, headers: Headers, isHttps: boolean): Verdict {
  const agent = headers.get("user-agent") ?? "";
  const address = addressOf(headers);
  const pass = new RegExp(`(?:^|;\\s*)${COOKIE}=([^;]+)`).exec(headers.get("cookie") ?? "")?.[1];

  const visitor = `${address} ${agent}`;
  if (pathname === TRAP_PATH) trap(visitor);
  if (isRefusedBot(agent) || isTrapped(visitor)) return { refusal: refuse(403, "Automated access is not allowed") };

  const hasPass = isPass(pass, agent);
  if (pathname.startsWith("/api/")) {
    if (!isWithinLimit(`api ${address}`, PER_ADDRESS)) return { refusal: refuse(429, "Too many requests") };
    if (!isFromThisSite(headers)) return { refusal: refuse(403, "Not available") };
    if (pathname !== "/api/session") {
      if (!hasPass) return { refusal: refuse(401, "Not available") };
      if (!isWithinLimit(`pass ${pass}`, PER_VISITOR)) return { refusal: refuse(429, "Too many requests") };
      return { cookie: null };
    }
  } else if (!isWithinLimit(`page ${address}`, PAGES_PER_ADDRESS)) {
    return { refusal: refuse(429, "Too many requests") };
  }
  if (hasPass) return { cookie: null };
  return { cookie: `${COOKIE}=${makePass(agent)}; Path=/; Max-Age=${PASS_SECONDS}; HttpOnly; SameSite=Strict${isHttps ? "; Secure" : ""}` };
}
