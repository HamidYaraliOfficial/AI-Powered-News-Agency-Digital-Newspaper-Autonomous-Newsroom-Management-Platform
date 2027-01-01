import type { MetadataRoute } from "next";
import { getServerNewsCategories, getServerNewsTags, getServerSitemapEntries, getSiteUrl } from "@/lib/public-server";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = getSiteUrl();
  const routes: MetadataRoute.Sitemap = [
    { url: base, changeFrequency: "hourly", priority: 1 },
    { url: base + "/search", changeFrequency: "daily", priority: 0.8 },
    { url: base + "/archive", changeFrequency: "daily", priority: 0.6 },
    { url: base + "/tags", changeFrequency: "daily", priority: 0.6 },
  ];

  try {
    const [articles, categories, tags] = await Promise.all([
      getServerSitemapEntries(50000),
      getServerNewsCategories(),
      getServerNewsTags(),
    ]);
    for (const article of articles) {
      routes.push({
        url: base + "/news/" + encodeURIComponent(article.slug),
        lastModified: new Date(article.published_at),
        changeFrequency: "monthly",
        priority: 0.7,
      });
    }
    for (const category of categories) {
      routes.push({
        url: base + "/category/" + encodeURIComponent(category.slug),
        changeFrequency: "daily",
        priority: 0.6,
      });
    }
    for (const tag of tags) {
      routes.push({
        url: base + "/tag/" + encodeURIComponent(tag.slug),
        changeFrequency: "daily",
        priority: 0.5,
      });
    }
  } catch {
    // Keep the static public routes available when the content API is temporarily down.
  }

  return routes;
}
