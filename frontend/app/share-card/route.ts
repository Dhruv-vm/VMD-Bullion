import { shareRate } from "../../lib/rate-board";
import { cached } from "../../lib/server/cache";
import { drawCard } from "../../lib/server/card";
import { getLive } from "../../lib/server/site-data";

export const dynamic = "force-dynamic";

/** The picture apps show for a shared link. Always drawn from the current rate; nothing in the address can change it. */
export async function GET() {
  const share = shareRate((await getLive()).rates);
  const { value } = await cached(`card ${share?.date} ${share?.price}`, 60 * 60_000, async () => drawCard(share));
  return new Response(value, {
    // An app may keep it for five minutes. Without a rate it is not kept at all.
    headers: { "Content-Type": "image/png", "Cache-Control": share ? "public, max-age=300" : "no-store" },
  });
}
