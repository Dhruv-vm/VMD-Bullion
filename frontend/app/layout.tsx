import type { Metadata, Viewport } from "next";
import "@fontsource-variable/geist/index.css";
import "@fontsource/unbounded/latin-700.css";
import "@fontsource/unbounded/latin-ext-700.css"; // has the rupee sign
import { SPLASH_SCRIPT, Splash } from "../components/bullion/Loader";
import { setting } from "../lib/server/runtime";
import "./globals.css";

export const metadata: Metadata = {
  applicationName: "VMD Bullion",
  title: "VMD Bullion: live gold and silver rates",
  description: "Live gold and silver rates for Chennai, updated through the day",
  appleWebApp: { capable: true, title: "VMD Bullion", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = {
  themeColor: "#5e0f2b",
  viewportFit: "cover",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const analytics = setting("CF_ANALYTICS_TOKEN");
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className="h-full antialiased"
    >
      {/* Extensions such as Grammarly add attributes to <body> before React starts, and the script below adds a class to <html> */}
      <body className="min-h-full flex flex-col" suppressHydrationWarning>
        <script dangerouslySetInnerHTML={{ __html: SPLASH_SCRIPT }} />
        <Splash />
        {children}
        {/* Counts visits with Cloudflare Web Analytics, which sets no cookies. Off until a token is set. */}
        {analytics ? (
          <script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon={JSON.stringify({ token: analytics })} />
        ) : null}
      </body>
    </html>
  );
}
