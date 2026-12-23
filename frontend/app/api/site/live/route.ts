import { getLive } from "../../../../lib/server/site-data";

export const dynamic = "force-dynamic";

/** Only the moving prices. Guarded in proxy.ts. */
export async function GET() {
  return Response.json(await getLive(), { headers: { "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex" } });
}
