import type { NextConfig } from "next";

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
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'; base-uri 'self'; form-action 'self'" },
        ],
      },
    ];
  },
};

export default nextConfig;
