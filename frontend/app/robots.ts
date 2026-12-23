import type { MetadataRoute } from "next";
import { AI_BOTS, AI_TRAINING_NAMES, TRAP_PATH } from "../lib/server/bots";

/** Search engines may list the page. AI bots may not use the site, and nobody may read the API. Enforced in proxy.ts. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      { userAgent: "*", allow: "/", disallow: ["/api/", TRAP_PATH] },
      { userAgent: [...AI_BOTS, ...AI_TRAINING_NAMES], disallow: "/" },
    ],
  };
}
