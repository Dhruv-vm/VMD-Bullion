import type { Metadata, Viewport } from "next";
import "@fontsource-variable/geist/index.css";
import "@fontsource/unbounded/latin-700.css";
import "@fontsource/unbounded/latin-ext-700.css"; // has the rupee sign
import { FestivalGreeting } from "../components/bullion/Festival";
import { SPLASH_SCRIPT, Splash } from "../components/bullion/Loader";
import { festivalOn } from "../lib/festivals";
import { OLD_BROWSERS_SCRIPT } from "../lib/old-browsers";
import { setting } from "../lib/server/runtime";
import { version } from "../package.json";
import "./globals.css";

export const metadata: Metadata = {
  applicationName: "VMD Bullion",
  // Lets a phone add the site to its home screen. A plain file, so that it doesn't use up the hosting's daily requests
  manifest: "/brand/app.webmanifest",
  title: "VMD Bullion: live gold and silver rates",
  description: "Live gold and silver rates, updated through the day",
  appleWebApp: { capable: true, title: "VMD Bullion", statusBarStyle: "black-translucent" },
  // Which version this is, for scripts/release/health_check.mjs
  other: { "app-version": version },
};

export const viewport: Viewport = {
  themeColor: "#5e0f2b",
  viewportFit: "cover",
};

/** Outside the component, because the time is not the same on every render. */
const serverTime = () => Date.now();

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const festival = festivalOn(serverTime());
  const analytics = setting("CF_ANALYTICS_TOKEN");
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className="h-full antialiased"
    >
      {/* Extensions such as Grammarly add attributes to <body> before React starts, and the script below adds a class to <html> */}
      <body className="min-h-full flex flex-col" suppressHydrationWarning>
        <script dangerouslySetInnerHTML={{ __html: OLD_BROWSERS_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: SPLASH_SCRIPT }} />
        {festival ? <FestivalGreeting festival={festival} /> : null}
        <Splash onlyOnReload={Boolean(festival)} />
        {children}
        {/* Counts visits with Cloudflare Web Analytics, which sets no cookies. Off until a token is set. */}
        {analytics ? (
          <script type="module" defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon={JSON.stringify({ token: analytics })} />
        ) : null}
      </body>
    </html>
  );
}
