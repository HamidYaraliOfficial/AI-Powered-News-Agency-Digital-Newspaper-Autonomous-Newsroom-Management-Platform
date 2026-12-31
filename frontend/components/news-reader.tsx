"use client";

import { useEffect, useState } from "react";
import { ApiError, getPublishedNewsArticle, NewsPublicItem } from "@/lib/api";

export function NewsReader({ slug, siteUrl }: { slug: string; siteUrl: string }) {
  const [article, setArticle] = useState<NewsPublicItem | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    getPublishedNewsArticle(slug)
      .then((item) => {
        if (active) setArticle(item);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 404) setNotFound(true);
        else setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  if (notFound) {
    return <main className="news-reader"><p>این خبر پیدا نشد یا هنوز منتشر نشده است.</p><a href="/">بازگشت به روزنامه</a></main>;
  }
  if (failed) {
    return <main className="news-reader"><p>دریافت خبر ممکن نشد.</p><a href="/">بازگشت به روزنامه</a></main>;
  }
  if (!article) {
    return <main className="news-reader"><p>در حال دریافت خبر...</p></main>;
  }

  const canonicalUrl = siteUrl + "/news/" + encodeURIComponent(article.slug);
  const structuredData = {
    "@context": "https://schema.org",
    "@type": "NewsArticle",
    headline: article.title,
    description: article.summary,
    datePublished: article.published_at,
    dateModified: article.published_at,
    mainEntityOfPage: {
      "@type": "WebPage",
      "@id": canonicalUrl,
    },
    publisher: {
      "@type": "Organization",
      name: "دیدبان",
    },
  };
  const structuredDataText = JSON.stringify(structuredData).replace(/</g, "\\u003c");

  return (
    <main className="news-reader">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: structuredDataText }}
      />
      <header className="news-reader-top">
        <a className="news-reader-brand" href="/">دیدبان.</a>
        <div className="news-reader-actions">
          <a href="/">صفحهٔ اصلی</a>
          <button type="button" onClick={() => window.print()}>چاپ خبر</button>
        </div>
      </header>
      <article>
        <span className="eyebrow">خبر منتشرشده · نسخهٔ {article.version_number}</span>
        <h1>{article.title}</h1>
        {article.subtitle && <p className="news-reader-subtitle">{article.subtitle}</p>}
        <div className="news-reader-meta">
          <time dateTime={article.published_at}>{new Date(article.published_at).toLocaleString("fa-IR")}</time>
          <span>زمان مطالعهٔ تقریبی</span>
        </div>
        <p className="news-reader-summary">{article.summary}</p>
        <div className="news-reader-body">{article.body}</div>
      </article>
      <footer className="news-reader-footer">
        <span>دیدبان · روزنامهٔ دیجیتال</span>
        <a href="/">بازگشت به صفحهٔ اصلی</a>
      </footer>
    </main>
  );
}
