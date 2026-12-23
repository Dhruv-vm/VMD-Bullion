import type { Metadata } from "next";
import { Notice, noticeButton } from "../components/bullion/Notice";

export const metadata: Metadata = { title: "Page not found, VMD Bullion", robots: { index: false } };

export default function NotFound() {
  return (
    <Notice title="This page isn’t here" text="The link may be old or have a typing mistake. All our rates are on one page." whenOnline="It’s the address that’s wrong.">
      {/* A full load, not a jump inside the app, so the visitor also gets a new pass */}
      {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
      <a href="/" className={noticeButton}>See today&rsquo;s rates</a>
    </Notice>
  );
}
