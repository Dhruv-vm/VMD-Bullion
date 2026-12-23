import { type NextRequest, NextResponse } from "next/server";
import { judge } from "./lib/server/gate";
import { host } from "./lib/server/runtime";

/** Guards the page and its API. The rules are in lib/server/gate.ts. */
export function proxy(request: NextRequest) {
  // On Cloudflare worker/index.ts has already asked, and asking twice would count each visit twice. It also answers the
  // API itself, so an API request that gets this far came by a trick address and is turned away.
  if (host().RATES) return request.nextUrl.pathname.startsWith("/api/") ? new NextResponse(null, { status: 404 }) : NextResponse.next();
  const isHttps = request.nextUrl.protocol === "https:" || request.headers.get("x-forwarded-proto") === "https";
  const verdict = judge(request.nextUrl.pathname, request.headers, isHttps);
  if ("refusal" in verdict) return verdict.refusal;
  const response = NextResponse.next();
  if (verdict.cookie) response.headers.append("Set-Cookie", verdict.cookie);
  return response;
}

export const config = { matcher: ["/", "/share-card", "/api/:path*", "/rates-export"] };
