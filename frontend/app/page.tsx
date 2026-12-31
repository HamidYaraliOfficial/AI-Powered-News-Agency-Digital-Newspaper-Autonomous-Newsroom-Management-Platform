import { CategoryNavigation } from "@/components/category-navigation";
import { NewsletterSignup } from "@/components/newsletter-signup";
import { getServerBreakingNews, getServerHomepage, getServerNewsCategories, getServerNewsFeed } from "@/lib/public-server";

const breakingLabels: Record<string, string> = {
  normal: "خبر فوری",
  important: "خبر مهم",
  urgent: "فوری",
  critical: "بحرانی",
};

export default async function HomePage() {
  const [articles, categories, homepage, breakingItems] = await Promise.all([
    getServerNewsFeed(100).catch(() => []),
    getServerNewsCategories().catch(() => []),
    getServerHomepage().catch(() => null),
    getServerBreakingNews().catch(() => []),
  ]);
  const categoryNames = new Map(categories.map((category) => [category.id, category.name]));
  const configuredSections = homepage?.sections ?? [];
  const leadSection = configuredSections.find((section) => section.section_type === "lead");
  const featuredSection = configuredSections.find((section) => section.section_type === "featured");
  const breakingSection = configuredSections.find((section) => section.section_type === "breaking");
  const lead = homepage ? leadSection?.stories[0] : articles[0];
  const featuredStories = homepage
    ? (featuredSection?.stories ?? []).filter((story) => story.id !== lead?.id).slice(0, 3)
    : articles.slice(1, 4);

  const usedStoryIds = new Set<string>();
  if (lead) usedStoryIds.add(lead.id);
  for (const story of featuredStories) usedStoryIds.add(story.id);
  const contentSections = configuredSections
    .filter((section) =>
      section.section_type !== "breaking" &&
      section.section_type !== "lead" &&
      !(section.section_type === "featured" && lead)
    )
    .map((section) => ({
      ...section,
      stories: section.stories.filter((story) => {
        if (usedStoryIds.has(story.id)) return false;
        usedStoryIds.add(story.id);
        return true;
      }),
    }));

  const breakingStory = breakingSection?.stories[0];
  const liveBreaking = breakingItems[0];
  const breakingHeadline = liveBreaking ?? breakingStory ?? (!homepage ? articles[0] : null);
  const breakingPriority = liveBreaking?.priority ?? breakingSection?.breaking_priority ?? "normal";
  const breakingLabels: Record<string, string> = {
    normal: "خبر",
    important: "خبر مهم",
    urgent: "فوری",
    critical: "بحرانی",
  };
  const today = new Intl.DateTimeFormat("fa-IR", {
    dateStyle: "full",
    timeZone: "Asia/Tehran",
  }).format(new Date());

  return (
    <main className="site-shell" data-homepage-theme={homepage?.theme ?? "editorial"}>
      <div className="utility-bar">
        <span>خبرهای منتشرشده پس از عبور از فرایند تحریریه</span>
        <time>{today}</time>
      </div>

      <header className="masthead">
        <div className="masthead-meta">
          <span>خبر، زمینه، شواهد</span>
          <span>نسخهٔ فارسی · راست‌چین</span>
        </div>
        <a className="brand" href="/" aria-label="صفحه اصلی">دیدبان<span>.</span></a>
        <p className="brand-subtitle">روزنامهٔ دیجیتال و تحریریهٔ هوشمند</p>
        <CategoryNavigation />
        <div className="journalist-directory-nav">
          <a href="/journalists">خبرنگاران و نویسندگان</a>
        </div>
      </header>

      {breakingHeadline ? (
        <div className="breaking-line" data-priority={breakingPriority}>
          <strong>{breakingLabels[breakingPriority] ?? "خبر فوری"}</strong>
          <a href={"/news/" + breakingHeadline.slug}>{breakingHeadline.title}</a>
        </div>
      ) : (
        <div className="breaking-line">
          <strong>تحریریهٔ دیدبان</strong>
          <span>هنوز خبر فوری فعالی وجود ندارد؛ خبرهای منتشرشده پس از تأیید تحریریه نمایش داده می‌شوند.</span>
        </div>
      )}

      {lead ? (
        <section className="lead-grid" aria-labelledby="lead-title">
          <article className="lead-story">
            <div className="eyebrow">
              {lead.category_id ? categoryNames.get(lead.category_id) ?? "خبر" : "خبر منتشرشده"}
              {" · نسخهٔ " + lead.version_number}
            </div>
            <div className="lead-art" role="img" aria-label="نشان انتزاعی روزنامهٔ دیدبان">
              <div className="art-orbit orbit-one" />
              <div className="art-orbit orbit-two" />
              <div className="art-core">دیدبان</div>
            </div>
            <h1 id="lead-title"><a href={"/news/" + lead.slug}>{lead.title}</a></h1>
            {lead.subtitle && <p className="lead-summary">{lead.subtitle}</p>}
            <p className="lead-summary">{lead.summary}</p>
            <div className="story-meta">
              <span>نسخهٔ تأییدشده و منتشرشده</span>
              <time dateTime={lead.published_at}>
                {new Date(lead.published_at).toLocaleDateString("fa-IR", { timeZone: "Asia/Tehran" })}
              </time>
            </div>
          </article>

          <aside className="side-stories">
            <div className="side-heading">
              <span>{featuredSection?.title ?? "تازه‌های تحریریه"}</span>
              <span>{featuredStories.length.toLocaleString("fa-IR")}</span>
            </div>
            {featuredStories.length === 0 ? (
              <p className="news-empty">خبر دیگری برای نمایش وجود ندارد.</p>
            ) : featuredStories.map((story, index) => (
              <article className="side-story" key={story.id}>
                <span className="eyebrow">
                  {story.category_id ? categoryNames.get(story.category_id) ?? "خبر" : "منتشرشده"}
                </span>
                <h2><a href={"/news/" + story.slug}>{story.title}</a></h2>
                <p>{story.summary}</p>
                <span className="story-number">۰{index + 2}</span>
              </article>
            ))}
          </aside>
        </section>
      ) : (
        <section className="home-empty-state">
          <span className="eyebrow">دیدبان · روزنامهٔ دیجیتال</span>
          <h1>روزنامه برای خبر دقیق؛ تحریریه برای تصمیم مسئولانه</h1>
          <p>در حال حاضر خبر منتشرشده‌ای وجود ندارد یا سردبیر جایگاه خبر اصلی را غیرفعال کرده است. پیش‌نویس‌ها و مطالب در حال بررسی در صفحهٔ عمومی نمایش داده نمی‌شوند.</p>
          <a className="newsroom-primary-link" href="/search">جست‌وجو در آرشیو عمومی</a>
        </section>
      )}

      {contentSections.map((section) => (
        <section
          className={"latest-section homepage-dynamic-section homepage-section--" + section.theme}
          key={section.id}
          data-section-type={section.section_type}
        >
          <div className="section-heading">
            <h2>{section.title}</h2>
            <span className="homepage-section-count">{section.stories.length.toLocaleString("fa-IR")} خبر</span>
          </div>
          {section.stories.length === 0 ? (
            <p className="news-empty">در بازهٔ زمانی تعیین‌شده خبری برای این بخش وجود ندارد.</p>
          ) : (
            <div className="live-news-grid">
              {section.stories.map((story) => (
                <article className="live-news-card" key={story.id}>
                  <a className="story-card-link" href={"/news/" + story.slug}>
                    <span className="eyebrow">
                      {story.category_id ? categoryNames.get(story.category_id) ?? "خبر" : section.title}
                    </span>
                    <h3>{story.title}</h3>
                    <p>{story.summary}</p>
                  </a>
                  <time className="live-news-date" dateTime={story.published_at}>
                    {new Date(story.published_at).toLocaleDateString("fa-IR", { timeZone: "Asia/Tehran" })}
                  </time>
                </article>
              ))}
            </div>
          )}
        </section>
      ))}

      {!homepage && (
        <section className="latest-section">
          <div className="section-heading">
            <h2>از تحریریه</h2>
            <a href="/search">همهٔ خبرها ←</a>
          </div>
          {articles.length <= 1 ? (
            <p className="news-empty">خبرهای منتشرشدهٔ بعدی در این بخش قرار می‌گیرند.</p>
          ) : (
            <div className="live-news-grid">
              {articles.slice(4, 8).map((story) => (
                <article className="live-news-card" key={story.id}>
                  <a className="story-card-link" href={"/news/" + story.slug}>
                    <span className="eyebrow">
                      {story.category_id ? categoryNames.get(story.category_id) ?? "خبر" : "منتشرشده"}
                    </span>
                    <h3>{story.title}</h3>
                    <p>{story.summary}</p>
                  </a>
                  <time className="live-news-date" dateTime={story.published_at}>
                    {new Date(story.published_at).toLocaleDateString("fa-IR", { timeZone: "Asia/Tehran" })}
                  </time>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      <NewsletterSignup />

      <footer className="site-footer">
        <a className="footer-brand" href="/">دیدبان.</a>
        <p>انتشار مسئولانه با تفکیک روشن میان پیش‌نویس، شواهد و خبر تأییدشده.</p>
        <nav className="reader-service-links" aria-label="خدمات خوانندگان">
          <a href="/feedback">ثبت اصلاحیه یا شکایت</a>
          <a href="/feedback#track">پیگیری درخواست خواننده</a>
        </nav>
        <span>© {new Date().getFullYear().toLocaleString("fa-IR")} · دیدبان</span>
      </footer>
    </main>
  );
}
