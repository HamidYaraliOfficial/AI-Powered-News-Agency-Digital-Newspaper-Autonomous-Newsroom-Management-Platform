import { notFound } from "next/navigation";
import { publicMediaUrl, type NewsPublicTimeline } from "@/lib/api";
import { PrintButton } from "@/components/print-button";
import { SaveNewsButton } from "@/components/save-news-button";
import { NewsMediaGallery } from "@/components/news-media-gallery";
import { NewsComments } from "@/components/news-comments";
import { getServerPublicNotice, getServerPublicTimeline, getServerPublishedArticle, getServerRelatedNews, getSiteUrl } from "@/lib/public-server";

function PublicReportingTimeline({ timeline }: { timeline: NewsPublicTimeline | null }) {
  if (!timeline || timeline.items.length === 0) return null;

  return (
    <section className="public-reporting-timeline" aria-labelledby="public-reporting-timeline-title">
      <header className="public-reporting-timeline-header">
        <span className="eyebrow">شفافیت تحریریه</span>
        <h2 id="public-reporting-timeline-title">خط زمانی عمومی خبر</h2>
      </header>
      <ol>
        {timeline.items.map((item) => (
          <li key={item.event_type + "-" + item.occurred_at}>
            <div className="public-reporting-timeline-entry">
              <strong>{item.label}</strong>
              <p>{item.message}</p>
              <time dateTime={item.occurred_at}>
                {new Date(item.occurred_at).toLocaleString("fa-IR")}
              </time>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}


export async function NewsReader({ slug }: { slug: string }) {
  const [article, timeline] = await Promise.all([
    getServerPublishedArticle(slug),
    getServerPublicTimeline(slug),
  ]);
  if (!article) {
    const notice = await getServerPublicNotice(slug);
    if (!notice) notFound();
    return (
      <main className="news-reader">
        <header className="news-reader-top">
          <a className="news-reader-brand" href="/">دیدبان.</a>
          <div className="news-reader-actions">
            <a href="/">صفحهٔ اصلی</a>
            <a href="/archive">آرشیو</a>
          </div>
        </header>
        <article className="public-notice-page">
          <span className="eyebrow">اطلاعیهٔ عمومی تحریریه</span>
          <h1>
            {notice.notice_type === "retraction"
              ? "اطلاعیهٔ ابطال خبر"
              : notice.notice_type === "withdrawal"
                ? "اطلاعیهٔ خارج‌شدن خبر از انتشار"
                : "اطلاعیهٔ اصلاح خبر"}
          </h1>
          <p className="public-notice-message">{notice.message}</p>
          <div className="news-reader-meta">
            <time dateTime={notice.notice_at}>{new Date(notice.notice_at).toLocaleString("fa-IR")}</time>
            {notice.public_version_number !== null && <span>آخرین نسخهٔ عمومی: {notice.public_version_number}</span>}
          </div>
          <p className="tip-privacy-note">برای حفاظت از یکپارچگی فرایند تحریریه، این صفحه فقط اطلاعیهٔ عمومی را نمایش می‌دهد و یادداشت‌ها و جزئیات داخلی بررسی را منتشر نمی‌کند.</p>
        </article>
        <PublicReportingTimeline timeline={timeline} />
        <footer className="news-reader-footer">
          <span>دیدبان · روزنامهٔ دیجیتال</span>
          <a href="/">بازگشت به صفحهٔ اصلی</a>
        </footer>
      </main>
    );
  }

  const relatedStories = await getServerRelatedNews(slug, 6);
  const visualMedia = article.media_assets.filter((media) =>
    media.media_type === "image" ||
    media.media_type === "illustration" ||
    media.media_type === "infographic"
  );
  const playbackMedia = article.media_assets.filter((media) =>
    media.media_type === "video" ||
    media.media_type === "audio" ||
    media.media_type === "document" ||
    media.media_type === "other"
  );
  const siteUrl = getSiteUrl();
  const canonicalUrl = siteUrl + "/news/" + encodeURIComponent(article.slug);
  const structuredData = {
    "@context": "https://schema.org",
    "@type": "NewsArticle",
    headline: article.title,
    description: article.summary,
    keywords: article.tags?.map((tag) => tag.name),
    datePublished: article.published_at,
    dateModified: article.public_notice_at ?? article.published_at,
    author: article.reporter
      ? {
          "@type": "Person",
          name: article.reporter.display_name,
          url: siteUrl + "/journalists/" + encodeURIComponent(article.reporter.slug),
        }
      : { "@type": "Organization", name: "دیدبان" },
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
          {article.reporter ? (
            <a className="news-reader-byline" href={"/journalists/" + encodeURIComponent(article.reporter.slug)}>
              {article.reporter.display_name}
              {article.reporter.job_title ? " · " + article.reporter.job_title : ""}
            </a>
          ) : <span className="news-reader-byline">تحریریهٔ دیدبان</span>}
        </div>
        {article.tags && article.tags.length > 0 && (
          <nav className="news-reader-tags" aria-label="برچسب‌های خبر">
            {article.tags.map((tag) => (
              <a key={tag.id} href={"/tag/" + encodeURIComponent(tag.slug)}>
                #{tag.name}
              </a>
            ))}
          </nav>
        )}
        {article.public_notice && (
          <aside className="public-correction-notice" aria-label="اطلاعیه اصلاح خبر">
            <strong>اطلاعیهٔ اصلاحیه</strong>
            <p>{article.public_notice}</p>
            {article.public_notice_at && (
              <time dateTime={article.public_notice_at}>
                {new Date(article.public_notice_at).toLocaleString("fa-IR")}
              </time>
            )}
          </aside>
        )}
        <PublicReportingTimeline timeline={timeline} />
        <p className="news-reader-summary">{article.summary}</p>
        <SaveNewsButton slug={article.slug} />
        <div className="news-reader-body">{article.body}</div>
        {visualMedia.length > 0 && (
          <NewsMediaGallery assets={visualMedia} />
        )}
        {playbackMedia.length > 0 && (
          <section className="news-reader-media-playback" aria-label="ویدئو، صوت و اسناد خبر">
            {playbackMedia.map((media) => (
              <figure key={media.id} className="news-reader-media-item">
                {media.media_type === "video" ? (
                  <video
                    controls
                    preload="metadata"
                    src={publicMediaUrl(media.media_url)}
                    aria-label={"پخش ویدئو: " + media.title}
                  >
                    مرورگر شما از پخش ویدئو پشتیبانی نمی‌کند.{" "}
                    <a href={publicMediaUrl(media.media_url)}>دریافت فایل ویدئو: {media.title}</a>
                  </video>
                ) : media.media_type === "audio" ? (
                  <audio
                    controls
                    preload="metadata"
                    src={publicMediaUrl(media.media_url)}
                    aria-label={"پخش صوت: " + media.title}
                  >
                    مرورگر شما از پخش صوت پشتیبانی نمی‌کند.{" "}
                    <a href={publicMediaUrl(media.media_url)}>دریافت فایل صوتی: {media.title}</a>
                  </audio>
                ) : (
                  <a href={publicMediaUrl(media.media_url)} rel="noopener noreferrer" target="_blank">
                    {media.title}
                  </a>
                )}
                {(media.caption || media.attribution) && (
                  <figcaption>
                    {media.caption && <span>{media.caption}</span>}
                    {media.attribution && <small>{media.attribution}</small>}
                  </figcaption>
                )}
              </figure>
            ))}
          </section>
        )}
      </article>
      {relatedStories.length > 0 && (
        <section className="related-stories-section" aria-labelledby="related-stories-title">
          <div className="related-stories-heading">
            <span className="eyebrow">ادامهٔ مطالعه</span>
            <h2 id="related-stories-title">خبرهای مرتبط</h2>
          </div>
          <div className="related-stories-grid">
            {relatedStories.map((story) => (
              <article className="related-story-card" key={story.id}>
                <a href={"/news/" + encodeURIComponent(story.slug)}>
                  <span className="eyebrow">خبر منتشرشده · نسخهٔ {story.version_number}</span>
                  <h3>{story.title}</h3>
                  <p>{story.summary}</p>
                </a>
                {story.tags.length > 0 && (
                  <nav className="related-story-tags" aria-label={"برچسب‌های " + story.title}>
                    {story.tags.slice(0, 3).map((tag) => (
                      <a key={tag.id} href={"/tag/" + encodeURIComponent(tag.slug)}>#{tag.name}</a>
                    ))}
                  </nav>
                )}
                <time dateTime={story.published_at}>
                  {new Date(story.published_at).toLocaleDateString("fa-IR")}
                </time>
              </article>
            ))}
          </div>
        </section>
      )}
      <NewsComments slug={article.slug} />
      <footer className="news-reader-footer">
        <span>دیدبان · روزنامهٔ دیجیتال</span>
        <a href="/">بازگشت به صفحهٔ اصلی</a>
      </footer>
    </main>
  );
}
