import type { MetadataRoute } from "next";
import { AI_BOTS, AI_TRAINING_NAMES, TRAP_PATH } from "../lib/server/bots";
import { setting } from "../lib/server/runtime";

export const dynamic = "force-dynamic";

/** Search engines may list the page. AI bots may not use the site, and nobody may read the API. Enforced in proxy.ts. */
export default function robots(): MetadataRoute.Robots {
  const site = setting("SITE_URL");
  return {
    ...(site ? { sitemap: new URL("/sitemap.xml", site).href } : {}),
    rules: [
      { userAgent: "*", allow: "/", disallow: ["/api/", TRAP_PATH] },
      { userAgent: [...AI_BOTS, ...AI_TRAINING_NAMES], disallow: "/" },
    ],
  };
}
