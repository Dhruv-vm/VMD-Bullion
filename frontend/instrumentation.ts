/** Fetches everything once when the server starts, so the first visitor doesn't wait for it. */
export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs" || process.env.NEXT_PHASE === "phase-production-build") return;
  const { getSite } = await import("./lib/server/site-data");
  const warm = async (triesLeft: number) => {
    const site = await getSite().catch(() => null);
    if ((!site?.ok || !site.next || !site.news) && triesLeft > 0) setTimeout(() => void warm(triesLeft - 1), 2000);
  };
  void warm(30);
}
