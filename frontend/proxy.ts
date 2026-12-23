import { type NextRequest, NextResponse } from "next/server";
import { TRAP_PATH, isRefusedBot, isTrapped, trap } from "./lib/server/bots";
import { COOKIE, PASS_SECONDS, isFromThisSite, isPass, isWithinLimit, makePass } from "./lib/server/guard";

// One open page asks about 13 times a minute
const PER_VISITOR = 90;
const PER_ADDRESS = 600;
const PAGES_PER_ADDRESS = 120;

/** The visitor's address. A host sets it in its own header (CLIENT_IP_HEADER, such as cf-connecting-ip on Cloudflare). */
function addressOf(request: NextRequest): string {
  const own = process.env.CLIENT_IP_HEADER && request.headers.get(process.env.CLIENT_IP_HEADER);
  return own || request.headers.get("x-forwarded-for")?.split(",").at(-1)?.trim() || "unknown";
}

const refuse = (status: number, message: string) =>
  NextResponse.json({ error: message }, { status, headers: { "Cache-Control": "no-store", ...(status === 429 ? { "Retry-After": "60" } : {}) } });

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const agent = request.headers.get("user-agent") ?? "";
  const address = addressOf(request);
  const pass = request.cookies.get(COOKIE)?.value;

  const visitor = `${address} ${agent}`;
  if (pathname === TRAP_PATH) trap(visitor);
  if (isRefusedBot(agent) || isTrapped(visitor)) return refuse(403, "Automated access is not allowed");

  if (pathname.startsWith("/api/")) {
    if (!isWithinLimit(`api ${address}`, PER_ADDRESS)) return refuse(429, "Too many requests");
    if (!isFromThisSite(request.headers)) return refuse(403, "Not available");
    if (pathname !== "/api/session") {
      if (!pass || !isPass(pass, agent)) return refuse(401, "Not available");
      if (!isWithinLimit(`pass ${pass}`, PER_VISITOR)) return refuse(429, "Too many requests");
      return NextResponse.next();
    }
  } else if (!isWithinLimit(`page ${address}`, PAGES_PER_ADDRESS)) {
    return refuse(429, "Too many requests");
  }

  const response = NextResponse.next();
  if (!pass || !isPass(pass, agent)) {
    response.cookies.set(COOKIE, makePass(agent), {
      httpOnly: true,
      sameSite: "strict",
      secure: request.nextUrl.protocol === "https:" || request.headers.get("x-forwarded-proto") === "https",
      maxAge: PASS_SECONDS,
      path: "/",
    });
  }
  return response;
}

export const config = { matcher: ["/", "/api/:path*", "/rates-export"] };
