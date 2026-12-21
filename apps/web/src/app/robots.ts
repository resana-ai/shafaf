import type { MetadataRoute } from "next";
import { env } from "@/lib/env";

export default function robots(): MetadataRoute.Robots {
  const base = env().APP_URL;
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/"],
        disallow: ["/api/", "/me", "/contribute", "/employer", "/console", "/p/", "/en/p/", "/search"],
      },
    ],
    sitemap: `${base}/sitemap.xml`,
  };
}
