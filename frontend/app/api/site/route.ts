import { getSite } from "../../../lib/server/site-data";

export const dynamic = "force-dynamic";

/** Everything the page shows. Guarded in proxy.ts. */
export async function GET() {
  return Response.json(await getSite(), { headers: { "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex" } });
}
