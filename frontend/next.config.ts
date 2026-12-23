import type { NextConfig } from "next";

// The page may load code, styles, fonts, pictures and data only from this site, apart from Cloudflare's visit counter.
// Next.js writes small scripts into the page itself, which is why 'unsafe-inline' is needed.
const CONTENT_RULES = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com${process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self' data:",
  `connect-src 'self' https://cloudflareinsights.com${process.env.NODE_ENV === "development" ? " ws:" : ""}`,
  "object-src 'none'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // The development badge would sit on top of the phone menu
  devIndicators: { position: "top-right" },
  // Lets a phone on the same Wi-Fi open the development site. "Run VMD Bullion.command" sets it to this computer's address.
  allowedDevOrigins: process.env.VMD_LAN_HOST ? [process.env.VMD_LAN_HOST] : [],
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          // Reserves the rights to text and data mining (W3C TDM Reservation Protocol)
          { key: "TDM-Reservation", value: "1" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Content-Security-Policy", value: CONTENT_RULES },
          { key: "Strict-Transport-Security", value: "max-age=31536000" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
