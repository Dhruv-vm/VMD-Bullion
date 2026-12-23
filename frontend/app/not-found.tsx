import type { Metadata } from "next";
import { Notice, noticeButton } from "../components/bullion/Notice";
import { findRate, rupees } from "../lib/rate-board";
import { getLive } from "../lib/server/site-data";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Page not found, VMD Bullion", robots: { index: false } };

export default async function NotFound() {
  const gold = await getLive().then((live) => findRate(live.rates, "rate_22k")).catch(() => undefined);
  return (
    <Notice title="This page isn’t here" text="The link may be old or have a typing mistake. All our rates are on one page." whenOnline="It’s the address that’s wrong.">
      {/* A full load, not a jump inside the app, so the visitor also gets a new pass */}
      {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
      <a href="/" className={noticeButton}>{gold ? `See the rates: 22K is ${rupees(gold.latest_price)}` : "See the gold and silver rates"}</a>
    </Notice>
  );
}
