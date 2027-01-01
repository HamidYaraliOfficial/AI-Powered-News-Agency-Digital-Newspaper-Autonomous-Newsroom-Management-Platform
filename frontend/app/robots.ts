import type { MetadataRoute } from "next";
import { getSiteUrl } from "@/lib/public-server";

export default function robots(): MetadataRoute.Robots {
  const base = getSiteUrl();
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/news/", "/search", "/archive", "/category/", "/tags", "/tag/"],
        disallow: [
          "/admin/",
          "/api/",
          "/account/",
          "/login",
          "/newsroom/",
          "/submit-tip",
          "/verify-email",
          "/reset-password",
          "/newsletter/confirm",
          "/newsletter/unsubscribe",
        ],
      },
    ],
    sitemap: base + "/sitemap.xml",
    host: base,
  };
}
