import type { Metadata } from "next";
import { headers } from "next/headers";
import { Suspense } from "react";
import { LoadingScreen } from "../components/bullion/Loader";
import { RatesPage } from "../components/bullion/RatesPage";
import { shareRate } from "../lib/rate-board";
import { setting } from "../lib/server/runtime";
import { getLive, getSite } from "../lib/server/site-data";

export const dynamic = "force-dynamic";

/** The title and picture apps show for a shared link, with the rate at that moment. */
export async function generateMetadata(): Promise<Metadata> {
  const [share, asked] = await Promise.all([getLive().then((live) => shareRate(live.rates)), headers()]);
  const host = asked.get("host") ?? "localhost:3000";
  const site = setting("SITE_URL") || `${asked.get("x-forwarded-proto") === "https" ? "https" : "http"}://${host}`;
  const title = share ? `22K gold in Chennai, ${share.day}: ${share.price} a gram` : "VMD Bullion: live gold and silver rates";
  const description = "Live gold and silver rates for Chennai, updated through the day";
  // The rate and day are in the picture's address, so a new rate is a new picture to every app
  const picture = `/share-card${share ? `?v=${share.date}-${share.price.replace(/\D/g, "")}` : ""}`;
  return {
    metadataBase: new URL(site),
    alternates: { canonical: "/" },
    // Keeps search engines away while the site is being tried out
    ...(setting("HIDE_FROM_SEARCH") === "yes" ? { robots: { index: false, follow: false } } : {}),
    openGraph: { title, description, siteName: "VMD Bullion", type: "website", locale: "en_IN", images: [{ url: picture, width: 1200, height: 630, alt: title }] },
    twitter: { card: "summary_large_image", title, description, images: [picture] },
  };
}

async function Site() {
  return <RatesPage initial={await getSite()} />;
}

/** Built on the server with everything in it. The loader shows only while the server is still fetching. */
export default function Page() {
  return (
    <Suspense fallback={<LoadingScreen />}>
      <Site />
    </Suspense>
  );
}
