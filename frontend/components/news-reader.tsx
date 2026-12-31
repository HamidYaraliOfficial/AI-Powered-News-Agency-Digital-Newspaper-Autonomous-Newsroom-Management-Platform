import { notFound } from "next/navigation";
import { PrintButton } from "@/components/print-button";
import { SaveNewsButton } from "@/components/save-news-button";
import { getServerPublishedArticle, getSiteUrl } from "@/lib/public-server";

export async function NewsReader({ slug }: { slug: string }) {
  const article = await getServerPublishedArticle(slug);
  if (!article) notFound();

  const siteUrl = getSiteUrl();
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
          <a href="/rss.xml">RSS</a>
          <PrintButton />
        </div>
      </header>
      <article>
        <span className="eyebrow">خبر منتشرشده · نسخهٔ {article.version_number}</span>
        <h1>{article.title}</h1>
        {article.subtitle && <p className="news-reader-subtitle">{article.subtitle}</p>}
        <div className="news-reader-meta">
          <time dateTime={article.published_at}>{new Date(article.published_at).toLocaleString("fa-IR")}</time>
        </div>
        <p className="news-reader-summary">{article.summary}</p>
        <SaveNewsButton slug={article.slug} />
        <div className="news-reader-body">{article.body}</div>
      </article>
      <footer className="news-reader-footer">
        <span>دیدبان · روزنامهٔ دیجیتال</span>
        <a href="/">بازگشت به صفحهٔ اصلی</a>
      </footer>
    </main>
  );
}
