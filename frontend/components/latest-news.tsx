"use client";

import { useEffect, useState } from "react";
import { getPublishedNews, NewsPublicItem } from "@/lib/api";

export function LatestNews() {
  const [items, setItems] = useState<NewsPublicItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    getPublishedNews(6)
      .then((news) => {
        if (active) setItems(news);
      })
      .catch(() => {
        if (active) setFailed(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <p className="news-empty">در حال دریافت خبرهای منتشرشده...</p>;
  if (failed) return <p className="news-error">دریافت خبرها ممکن نشد؛ اتصال سرویس انتشار را بررسی کنید.</p>;
  if (items.length === 0) return <p className="news-empty">هنوز خبری منتشر نشده است. پس از تأیید تحریریه، خبرها در این بخش نمایش داده می‌شوند.</p>;

  return (
    <div className="live-news-grid">
      {items.map((item) => (
        <article className="live-news-card" key={item.id}>
          <a className="story-card-link" href={"/news/" + item.slug}>
            <span className="eyebrow">{item.category_id ? "خبر تحریریه" : "منتشرشده"}</span>
            <h3>{item.title}</h3>
            <p>{item.summary}</p>
          </a>
          <time className="live-news-date" dateTime={item.published_at}>
            {new Date(item.published_at).toLocaleDateString("fa-IR")}
          </time>
        </article>
      ))}
    </div>
  );
}
