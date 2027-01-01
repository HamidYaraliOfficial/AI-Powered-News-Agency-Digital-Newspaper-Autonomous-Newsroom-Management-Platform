import type { Metadata } from "next";
import { getServerNewsTags, getSiteUrl } from "@/lib/public-server";

export const metadata: Metadata = {
  title: "برچسب‌های خبری | دیدبان",
  description: "مرور موضوعی خبرهای منتشرشده بر اساس برچسب‌های تحریریهٔ دیدبان",
  alternates: { canonical: new URL("/tags", getSiteUrl()) },
  openGraph: {
    type: "website",
    title: "برچسب‌های خبری | دیدبان",
    description: "مرور موضوعی خبرهای منتشرشده بر اساس برچسب‌های تحریریهٔ دیدبان",
  },
};

export default async function TagsPage() {
  const tags = await getServerNewsTags().catch(() => []);

  return (
    <main className="site-shell browser-shell">
      <header className="browser-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Topic index · دیدبان</span>
        <h1>برچسب‌های خبری</h1>
        <p>موضوع‌های زیر فقط از نسخه‌های فعلی و منتشرشدهٔ خبرها استخراج شده‌اند. با انتخاب هر برچسب، خبرهای عمومی مرتبط را مرور کنید.</p>
      </header>

      {tags.length === 0 ? (
        <section className="home-empty-state">
          <h2>هنوز برچسب عمومی فعالی وجود ندارد</h2>
          <p>پس از انتشار خبرهای دارای برچسب، موضوع‌ها در این فهرست نمایش داده می‌شوند.</p>
          <a className="newsroom-primary-link" href="/search">جست‌وجو در خبرهای منتشرشده</a>
        </section>
      ) : (
        <section className="latest-section tag-directory-section" aria-labelledby="public-tags-title">
          <div className="section-heading">
            <h2 id="public-tags-title">موضوع‌ها</h2>
            <span>{tags.length.toLocaleString("fa-IR")} برچسب</span>
          </div>
          <nav className="public-tag-directory" aria-label="فهرست برچسب‌های خبری">
            {tags.map((tag) => (
              <a key={tag.id} href={"/tag/" + encodeURIComponent(tag.slug)}>
                <span>#{tag.name}</span>
                <span aria-hidden="true">←</span>
              </a>
            ))}
          </nav>
        </section>
      )}

      <footer className="site-footer">
        <a className="footer-brand" href="/">دیدبان.</a>
        <p>نمایهٔ موضوعی خبرهای تأییدشده و منتشرشده.</p>
        <a href="/search">جست‌وجوی پیشرفته</a>
      </footer>
    </main>
  );
}
