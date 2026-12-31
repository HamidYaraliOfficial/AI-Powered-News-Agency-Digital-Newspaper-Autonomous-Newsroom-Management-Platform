const sections = ["سیاست", "اقتصاد", "جهان", "فناوری", "فرهنگ", "جامعه", "ورزش"];

const stories = [
  { category: "ویژه‌نامه", title: "روایت داده‌ها؛ وقتی گزارش‌گری از عددها آغاز می‌شود", summary: "نمونه‌ای نمایشی از قالب گزارش بلند و روایت تحریریه‌ای؛ محتوای این صفحه خبر واقعی نیست." },
  { category: "تحلیل", title: "رسانه در عصر سامانه‌های هوشمند", summary: "این جایگاه برای تحلیل‌های تأییدشده و دارای منابع قابل پیگیری طراحی شده است." },
  { category: "فناوری", title: "زیرساخت دیجیتال و آینده اتاق‌های خبر", summary: "نمونه نمایشی کارت خبر برای نمایش زبان بصری نسخه نخست محصول." },
];

export default function HomePage() {
  return (
    <main className="site-shell">
      <div className="utility-bar">
        <span>نسخهٔ نمایشی محصول · محتوای این صفحه آزمایشی است</span>
        <span>پنج‌شنبه، ۱۰ دی ۱۴۰۵</span>
      </div>
      <header className="masthead">
        <div className="masthead-meta"><span>خبر، زمینه، شواهد</span><span>نسخهٔ فارسی · راست‌چین</span></div>
        <a className="brand" href="/" aria-label="صفحه اصلی">دیدبان<span>.</span></a>
        <p className="brand-subtitle">روزنامهٔ دیجیتال و تحریریهٔ هوشمند</p>
        <nav className="section-nav" aria-label="دسته‌بندی‌ها">
          {sections.map((section) => <a href="#" key={section}>{section}</a>)}
          <a className="account-link" href="/login">ورود / عضویت</a>
        </nav>
      </header>
      <div className="breaking-line">
        <strong>در حال توسعه</strong>
        <span>این نوار برای نمایش خبرهای فوریِ تأییدشده در نسخهٔ عملیاتی استفاده خواهد شد.</span>
      </div>
      <section className="lead-grid" aria-labelledby="lead-title">
        <article className="lead-story">
          <div className="eyebrow">پروندهٔ ویژه · نمونهٔ طراحی</div>
          <div className="lead-art" role="img" aria-label="تصویر انتزاعی معماری داده و اتاق خبر">
            <div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" />
            <div className="art-core">NEWS<br />ROOM</div>
          </div>
          <h1 id="lead-title">روزنامه‌ای برای خبرهای دقیق؛ تحریریه‌ای برای تصمیم‌های مسئولانه</h1>
          <p className="lead-summary">این صفحه، پوستهٔ اولیهٔ تجربهٔ انتشار است. هیچ‌یک از تیترها یا متن‌های نمونه، خبر یا ادعای واقعی دربارهٔ رویدادی جاری نیستند.</p>
          <div className="story-meta"><span>تحریریهٔ دیدبان</span><span>مطالعهٔ نمونه: ۴ دقیقه</span></div>
        </article>
        <aside className="side-stories">
          <div className="side-heading"><span>منتخب تحریریه</span><span>۰۱ — ۰۳</span></div>
          {stories.slice(1).map((story, index) => (
            <article className="side-story" key={story.title}>
              <span className="eyebrow">{story.category}</span>
              <h2>{story.title}</h2>
              <p>{story.summary}</p>
              <span className="story-number">۰{index + 2}</span>
            </article>
          ))}
        </aside>
      </section>
      <section className="latest-section">
        <div className="section-heading"><h2>از تحریریه</h2><span>قالب‌های محتوایی در حال آماده‌سازی</span></div>
        <div className="story-grid">
          {stories.map((story, index) => (
            <article className="story-card" key={story.title}>
              <div className={"card-art card-art-" + (index + 1)}><span>دیدبان / نمونه</span></div>
              <span className="eyebrow">{story.category}</span>
              <h3>{story.title}</h3>
              <p>{story.summary}</p>
            </article>
          ))}
        </div>
      </section>
      <footer className="site-footer">
        <a className="footer-brand" href="/">دیدبان.</a>
        <p>انتشار مسئولانه با تفکیک روشن میان پیش‌نویس، شواهد و خبر تأییدشده.</p>
        <span>© ۱۴۰۵ · نسخهٔ توسعه</span>
      </footer>
    </main>
  );
}
