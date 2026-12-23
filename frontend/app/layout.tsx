import type { Metadata } from "next";
import { Geist, Unbounded } from "next/font/google";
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
  description: "Live gold and silver rates from KJPL, with MJDTA, London and GRT Jewellers rates",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${unbounded.variable} h-full antialiased`}
    >
      {/* Extensions such as Grammarly add their own attributes to <body> before React starts */}
      <body className="min-h-full flex flex-col" suppressHydrationWarning>{children}</body>
    </html>
  );
}
