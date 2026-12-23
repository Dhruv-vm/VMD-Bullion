import type { Metadata, Viewport } from "next";
import { Geist, Unbounded } from "next/font/google";
import { SPLASH_SCRIPT, Splash } from "../components/bullion/Loader";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const unbounded = Unbounded({
  variable: "--font-unbounded",
  subsets: ["latin", "latin-ext"], // latin-ext has the rupee sign
  weight: "700",
});

export const metadata: Metadata = {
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
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${unbounded.variable} h-full antialiased`}
    >
      {/* Extensions such as Grammarly add attributes to <body> before React starts, and the script below adds a class to <html> */}
      <body className="min-h-full flex flex-col" suppressHydrationWarning>
        <script dangerouslySetInnerHTML={{ __html: SPLASH_SCRIPT }} />
        <Splash />
        {children}
        {/* Counts visits with Cloudflare Web Analytics, which sets no cookies. Off until a token is set. */}
        {process.env.CF_ANALYTICS_TOKEN ? (
          <script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon={JSON.stringify({ token: process.env.CF_ANALYTICS_TOKEN })} />
        ) : null}
      </body>
    </html>
  );
}
