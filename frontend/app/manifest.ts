import type { MetadataRoute } from "next";

/** Lets a phone add the site to its home screen and open it like an app. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "VMD Bullion",
    short_name: "VMD Bullion",
    description: "Today’s 22K gold rate in Chennai, with live gold and silver prices",
    start_url: "/",
    display: "standalone",
    background_color: "#5e0f2b",
    theme_color: "#5e0f2b",
    icons: [
      { src: "/brand/app-icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/brand/app-icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/brand/app-icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
