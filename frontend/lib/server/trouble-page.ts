import type { Host } from "./runtime";

/**
 * What a person sees when the site can't answer, in place of the browser's or Cloudflare's own error page. "trouble" is a
 * fault on our side, "busy" is too many pages asked for from one connection. The page is public/offline.html, which needs
 * nothing else from the site and tries again by itself.
 */
export async function troublePage(env: Host, kind: "trouble" | "busy"): Promise<Response> {
  const status = kind === "busy" ? 429 : 503;
  const headers = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "Retry-After": kind === "busy" ? "60" : "30",
    "X-Robots-Tag": "noindex",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000",
  };
  const files = env.ASSETS as { fetch(address: string): Promise<Response> } | undefined;
  const html = await files?.fetch("https://files/offline.html").then((file) => (file.ok ? file.text() : ""), () => "");
  return new Response(html ? html.replace('<html lang="en">', `<html lang="en" class="${kind}">`) : "The rates didn't load. Please try again in a minute.", { status, headers });
}

/** Whether a person is opening a page, as against a program or the page itself asking for data. */
export const isOpening = (request: Request): boolean => request.method === "GET" && (request.headers.get("accept") ?? "").includes("text/html") && !new URL(request.url).pathname.startsWith("/api/");
