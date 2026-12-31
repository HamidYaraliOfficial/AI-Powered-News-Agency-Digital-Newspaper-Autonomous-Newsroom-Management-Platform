import { getServerReporters } from "@/lib/public-server";

export const metadata = {
  title: "خبرنگاران و نویسندگان | دیدبان",
  description: "فهرست خبرنگاران، حوزه‌های تخصصی و گزارش‌های منتشرشده در روزنامه دیدبان.",
};

export default async function JournalistsPage() {
  const reporters = await getServerReporters().catch(() => []);
  return (
    <main className="site-shell journalist-directory-shell">
      <header className="browser-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">The newsroom · Byline directory</span>
        <h1>خبرنگاران و نویسندگان</h1>
        <p>پروفایل‌های تأییدشدهٔ کارکنان تحریریه و حوزه‌های تخصصی آن‌ها.</p>
      </header>
      {reporters.length === 0 ? (
        <section className="home-empty-state"><h2>پروفایل عمومی منتشرشده‌ای وجود ندارد.</h2><p>پس از تکمیل پروفایل و تأیید مدیر خبرگزاری، خبرنگاران در این فهرست نمایش داده می‌شوند.</p></section>
      ) : (
        <section className="journalist-directory-grid">
          {reporters.map((reporter) => (
            <article className="journalist-directory-card" key={reporter.slug}>
              <a href={"/journalists/" + encodeURIComponent(reporter.slug)}>
                {reporter.image_url ? (
                  <img src={reporter.image_url} alt={reporter.display_name} loading="lazy" />
                ) : (
                  <div className="journalist-avatar-placeholder" aria-hidden="true">{reporter.display_name.slice(0, 1)}</div>
                )}
                <div className="eyebrow">{reporter.job_title || "عضو تحریریه"}</div>
                <h2>{reporter.display_name}</h2>
                <p>{reporter.expertise.join(" · ") || "حوزه تخصصی ثبت نشده است."}</p>
                <small>{reporter.article_count.toLocaleString("fa-IR")} خبر منتشرشده</small>
              </a>
            </article>
          ))}
        </section>
      )}
      <footer className="site-footer"><a className="footer-brand" href="/">دیدبان.</a><p>شفافیت در هویت حرفه‌ای و مسئولیت انتشار خبر.</p></footer>
    </main>
  );
}
