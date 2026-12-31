import type { NewsCategoryItem, NewsPublicItem } from "@/lib/api";

const API_BASE =
  process.env.INTERNAL_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://localhost:8000";

export function getSiteUrl(): string {
  return (process.env.SITE_URL ?? "http://localhost:3000").replace(/\/+$/, "");
}

async function publicGet<T>(path: string): Promise<T> {
  const response = await fetch(API_BASE + path, {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error("Public API request failed with status " + response.status);
  }
  return response.json() as Promise<T>;
}

export async function getServerPublishedArticle(slug: string): Promise<NewsPublicItem | null> {
  try {
    return await publicGet<NewsPublicItem>("/api/news/" + encodeURIComponent(slug));
  } catch {
    return null;
  }
}

export async function getServerPublishedNews(maxItems = 500): Promise<NewsPublicItem[]> {
  const items: NewsPublicItem[] = [];
  const pageSize = 100;
  while (items.length < maxItems) {
    const offset = items.length;
    const batch = await publicGet<NewsPublicItem[]>(
      "/api/news?offset=" + offset + "&limit=" + Math.min(pageSize, maxItems - items.length),
    );
    items.push(...batch);
    if (batch.length < pageSize) break;
  }
  return items;
}

export async function getServerNewsCategories(): Promise<NewsCategoryItem[]> {
  return publicGet<NewsCategoryItem[]>("/api/news/categories");
}
