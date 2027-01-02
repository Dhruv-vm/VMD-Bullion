import type { Metadata } from "next";
import { headers } from "next/headers";
import { Suspense } from "react";
import { LoadingScreen } from "../components/bullion/Loader";
import { RatesPage } from "../components/bullion/RatesPage";
import { festivalOn } from "../lib/festivals";
import { METALS, type Metal, metalOf, shareRate } from "../lib/rate-board";
import { setting } from "../lib/server/runtime";
import { getLive, getSite } from "../lib/server/site-data";
import type { SiteData } from "../lib/site";

export const dynamic = "force-dynamic";

type Address = { searchParams: Promise<{ d?: string | string[] }> };

/** The title and picture apps show for a shared link, with the rate at that moment. */
export async function generateMetadata({ searchParams }: Address): Promise<Metadata> {
  const metal = metalOf((await searchParams).d);
  const [share, asked] = await Promise.all([getLive().then((live) => shareRate(live.rates, metal)), headers()]);
  const host = asked.get("host") ?? "localhost:3000";
  const site = setting("SITE_URL") || `${asked.get("x-forwarded-proto") === "https" ? "https" : "http"}://${host}`;
  const title = share ? `${METALS[metal].name}, ${share.day}: ${share.price} a gram` : "VMD Bullion: live gold and silver rates";
  const description = "Live gold and silver rates, updated through the day";
  const festival = festivalOn(Date.now());
  // The rate and day are in the picture's address, so a new rate is a new picture to every app
  const picture = `/share-card${share ? `?v=${share.date}-${share.price.replace(/\D/g, "")}${festival ? `-${festival.from}` : ""}${metal === "silver" ? "&metal=silver" : ""}` : ""}`;
  return {
    metadataBase: new URL(site),
    alternates: { canonical: "/" },
    // Keeps search engines away while the site is being tried out
    ...(setting("HIDE_FROM_SEARCH") === "yes" ? { robots: { index: false, follow: false } } : {}),
    openGraph: { title, description, siteName: "VMD Bullion", type: "website", locale: "en_IN", images: [{ url: picture, width: 1200, height: 630, alt: title }] },
    twitter: { card: "summary_large_image", title, description, images: [picture] },
  };
}

/** How long the page waits for its prices before it goes out with the loader first. They usually take less than 100 ms. */
const PATIENCE_MS = 700;

async function Site({ site, metal }: { site: Promise<SiteData>; metal: Metal }) {
  return <RatesPage initial={await site} initialMetal={metal} />;
}

/**
 * Built on the server with everything in it. With the loader in front, a browser hides the finished page for a moment even
 * when it is all there, so the loader is sent only when the prices really are slow.
 */
export default async function Page({ searchParams }: Address) {
  const site = getSite();
  const metal = metalOf((await searchParams).d);
  const isReady = await Promise.race([site.then(() => true), new Promise<boolean>((resolve) => setTimeout(() => resolve(false), PATIENCE_MS))]);
  if (isReady) return <RatesPage initial={await site} initialMetal={metal} />;
  return (
    <Suspense fallback={<LoadingScreen />}>
      <Site site={site} metal={metal} />
    </Suspense>
  );
}
