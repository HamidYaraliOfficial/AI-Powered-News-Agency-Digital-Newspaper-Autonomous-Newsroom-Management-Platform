import type {
  HomepagePublicData,
  NewsCategoryItem,
  NewsTag,
  NewsSearchItem,
  NewsPublicTimeline,
  NewsPublicItem,
  ReporterPublicListItem,
  ReporterPublicProfile,
  BreakingNewsPublicItem,
} from "@/lib/api";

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

export async function getServerRelatedNews(
  slug: string,
  limit = 6,
): Promise<NewsSearchItem[]> {
  const boundedLimit = Math.max(1, Math.min(12, Math.trunc(limit)));
  try {
    return await publicGet<NewsSearchItem[]>(
      "/api/news/" + encodeURIComponent(slug) + "/related?limit=" + boundedLimit,
    );
  } catch {
    return [];
  }
}


export async function getServerPublicTimeline(
  slug: string,
): Promise<NewsPublicTimeline | null> {
  try {
    return await publicGet<NewsPublicTimeline>(
      "/api/news/" + encodeURIComponent(slug) + "/timeline",
    );
  } catch {
    return null;
  }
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


export async function getServerNewsTags(): Promise<NewsTag[]> {
  return publicGet<NewsTag[]>("/api/news/tags");
}



export type ServerFeedItem = {
  id: string;
  slug: string;
  title: string;
  subtitle: string | null;
  summary: string;
  category_id: string | null;
  published_at: string;
  version_number: number;
};

export type ServerSitemapItem = {
  slug: string;
  published_at: string;
};

export async function getServerNewsFeed(limit = 100): Promise<ServerFeedItem[]> {
  return publicGet<ServerFeedItem[]>("/api/news/feed?limit=" + Math.max(1, Math.min(100, limit)));
}

export async function getServerSitemapEntries(maxItems = 50000): Promise<ServerSitemapItem[]> {
  const items: ServerSitemapItem[] = [];
  const pageSize = 1000;
  while (items.length < maxItems) {
    const batch = await publicGet<ServerSitemapItem[]>(
      "/api/news/sitemap?offset=" + items.length + "&limit=" + Math.min(pageSize, maxItems - items.length),
    );
    items.push(...batch);
    if (batch.length < pageSize) break;
  }
  return items;
}



export type ServerPublicNotice = {
  slug: string;
  notice_type: "correction" | "withdrawal" | "retraction";
  message: string;
  notice_at: string;
  public_version_number: number | null;
};

export async function getServerPublicNotice(slug: string): Promise<ServerPublicNotice | null> {
  try {
    return await publicGet<ServerPublicNotice>(
      "/api/news/public-notice/" + encodeURIComponent(slug),
    );
  } catch {
    return null;
  }
}


export async function getServerHomepage(): Promise<HomepagePublicData> {
  return publicGet<HomepagePublicData>("/api/homepage/public");
}


export async function getServerReporters(): Promise<ReporterPublicListItem[]> {
  return publicGet<ReporterPublicListItem[]>("/api/reporters");
}

export async function getServerReporter(slug: string): Promise<ReporterPublicProfile> {
  return publicGet<ReporterPublicProfile>("/api/reporters/" + encodeURIComponent(slug));
}


export async function getServerBreakingNews(): Promise<BreakingNewsPublicItem[]> {
  return publicGet<BreakingNewsPublicItem[]>("/api/breaking-news");
}
