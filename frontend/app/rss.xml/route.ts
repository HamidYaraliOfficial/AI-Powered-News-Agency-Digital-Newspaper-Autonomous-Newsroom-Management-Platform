import { getServerPublishedNews, getSiteUrl } from "@/lib/public-server";

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

export async function GET(): Promise<Response> {
  const base = getSiteUrl();
  let articles = [];
  try {
    articles = await getServerPublishedNews(100);
  } catch {
    return new Response("RSS feed temporarily unavailable", {
      status: 503,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Retry-After": "60" },
    });
  }

  const items = articles.map((article) => {
    const url = base + "/news/" + encodeURIComponent(article.slug);
    return [
      "<item>",
      "<title>" + escapeXml(article.title) + "</title>",
      "<description>" + escapeXml(article.summary) + "</description>",
      "<link>" + escapeXml(url) + "</link>",
      "<guid isPermaLink=\"true\">" + escapeXml(url) + "</guid>",
      "<pubDate>" + new Date(article.published_at).toUTCString() + "</pubDate>",
      "</item>",
    ].join("");
  }).join("");

  const xml = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<rss version="2.0"><channel>',
    "<title>" + escapeXml("دیدبان | روزنامهٔ دیجیتال") + "</title>",
    "<link>" + escapeXml(base) + "</link>",
    "<description>" + escapeXml("آخرین خبرهای منتشرشدهٔ روزنامهٔ دیدبان") + "</description>",
    "<language>fa</language>",
    "<lastBuildDate>" + new Date().toUTCString() + "</lastBuildDate>",
    items,
    "</channel></rss>",
  ].join("");

  return new Response(xml, {
    headers: {
      "Content-Type": "application/rss+xml; charset=utf-8",
      "Cache-Control": "public, max-age=300, stale-while-revalidate=600",
    },
  });
}
