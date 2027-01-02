import { cardFile, festivalOn } from "../../lib/festivals";
import { type Metal, shareRate } from "../../lib/rate-board";
import { cached } from "../../lib/server/cache";
import { drawCard } from "../../lib/server/card";
import { host } from "../../lib/server/runtime";
import { getLive } from "../../lib/server/site-data";

export const dynamic = "force-dynamic";

/** The festival's part of the picture, or null on other days and when it can't be read: the rate matters more. */
async function festivalBand(file: string | null): Promise<Uint8Array | null> {
  const files = host().ASSETS as { fetch(address: string): Promise<Response> } | undefined;
  if (!file || !files) return null;
  try {
    const answer = await files.fetch(`https://files.local${file}`);
    return answer.ok ? new Uint8Array(await answer.arrayBuffer()) : null;
  } catch {
    return null;
  }
}

/** The picture apps show for a shared link. Always drawn from the current rate; the address only picks the metal. */
export async function GET(request: Request) {
  const metal: Metal = new URL(request.url).searchParams.get("metal") === "silver" ? "silver" : "gold";
  const share = shareRate((await getLive()).rates, metal);
  const festival = festivalOn(Date.now());
  const file = festival ? cardFile(festival) : null;
  const { value } = await cached(`card ${metal} ${share?.date} ${share?.price} ${file}`, 60 * 60_000, async () => drawCard(share, await festivalBand(file), metal));
  return new Response(value, {
    // An app may keep it for five minutes. Without a rate it is not kept at all.
    headers: { "Content-Type": "image/png", "Cache-Control": share ? "public, max-age=300" : "no-store" },
  });
}
