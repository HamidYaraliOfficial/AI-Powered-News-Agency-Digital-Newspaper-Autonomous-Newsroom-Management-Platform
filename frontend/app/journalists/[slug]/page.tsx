import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getServerReporter } from "@/lib/public-server";

type ReporterPageProps = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: ReporterPageProps): Promise<Metadata> {
  const { slug } = await params;
  try {
    const reporter = await getServerReporter(slug);
    return {
      title: reporter.display_name + " | خبرنگاران دیدبان",
      description: reporter.biography || reporter.expertise.join("، "),
      alternates: { canonical: "/journalists/" + encodeURIComponent(slug) },
      openGraph: {
        type: "profile",
        title: reporter.display_name,
        description: reporter.biography || reporter.expertise.join("، "),
        ...(reporter.image_url ? { images: [reporter.image_url] } : {}),
      },
    };
  } catch {
    return { title: "پروفایل خبرنگار پیدا نشد", robots: { index: false, follow: false } };
  }
}

export default async function JournalistProfilePage({ params }: ReporterPageProps) {
  const { slug } = await params;
  let reporter;
  try {
    reporter = await getServerReporter(slug);
  } catch {
    notFound();
  }
  return (
    <main className="site-shell journalist-profile-shell">
      <header className="browser-header">
        <a className="auth-back" href="/journalists">← فهرست خبرنگاران</a>
        <span className="eyebrow">Verified newsroom profile</span>
      </header>
      <section className="journalist-profile-header">
        {reporter.image_url ? (
          <img src={reporter.image_url} alt={reporter.display_name} />
        ) : (
          <div className="journalist-avatar-placeholder large" aria-hidden="true">{reporter.display_name.slice(0, 1)}</div>
        )}
        <div>
          <span className="eyebrow">{reporter.job_title || "عضو تحریریه دیدبان"}</span>
          <h1>{reporter.display_name}</h1>
          {reporter.expertise.length > 0 && <p className="journalist-expertise">{reporter.expertise.join(" · ")}</p>}
          {reporter.biography && <p className="journalist-biography">{reporter.biography}</p>}
          <span className="journalist-article-count">{reporter.article_count.toLocaleString("fa-IR")} خبر منتشرشده</span>
        </div>
      </section>
      <section className="latest-section">
        <div className="section-heading"><h2>آثار منتشرشده</h2><span>{reporter.latest_articles.length.toLocaleString("fa-IR")} مورد اخیر</span></div>
        {reporter.latest_articles.length === 0 ? <p className="news-empty">هنوز خبری با نام این خبرنگار منتشر نشده است.</p> : (
          <div className="live-news-grid">
            {reporter.latest_articles.map((article) => (
              <article className="live-news-card" key={article.slug}>
                <a className="story-card-link" href={"/news/" + encodeURIComponent(article.slug)}>
                  <h3>{article.title}</h3>
                  <p>{article.summary}</p>
                </a>
                <time className="live-news-date" dateTime={article.published_at}>{new Date(article.published_at).toLocaleDateString("fa-IR")}</time>
              </article>
            ))}
          </div>
        )}
      </section>
      <footer className="site-footer"><a className="footer-brand" href="/">دیدبان.</a><p>محتوای فهرست‌شده صرفاً از نسخه‌های عمومی منتشرشده استخراج شده است.</p></footer>
    </main>
  );
}
