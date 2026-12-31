"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  NewsArchiveBucket,
  NewsCategoryItem,
  NewsSearchResult,
  getPublicNewsArchive,
  getPublicNewsCategories,
  searchPublishedNews,
} from "@/lib/api";

type BrowserMode = "search" | "archive";
type Filters = {
  q: string;
  category: string;
  year: string;
  month: string;
};

const MONTH_NAMES = [
  "ژانویه",
  "فوریه",
  "مارس",
  "آوریل",
  "مه",
  "ژوئن",
  "ژوئیه",
  "اوت",
  "سپتامبر",
  "اکتبر",
  "نوامبر",
  "دسامبر",
];

const INITIAL_FILTERS: Filters = {
  q: "",
  category: "",
  year: "",
  month: "",
};

export function NewsBrowser({ mode, initialCategorySlug }: { mode: BrowserMode; initialCategorySlug?: string }) {
  const [filters, setFilters] = useState<Filters>(() => ({
    ...INITIAL_FILTERS,
    category: initialCategorySlug ?? "",
  }));
  const [categories, setCategories] = useState<NewsCategoryItem[]>([]);
  const [archive, setArchive] = useState<NewsArchiveBucket[]>([]);
  const [result, setResult] = useState<NewsSearchResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [metaLoading, setMetaLoading] = useState(true);
  const [error, setError] = useState("");

  const categoryNames = useMemo(
    () => new Map(categories.map((category) => [category.id, category.name])),
    [categories],
  );

  const years = useMemo(
    () => [...new Set(archive.map((bucket) => bucket.year))].sort((a, b) => b - a),
    [archive],
  );

  async function runSearch(nextPage = 1, nextFilters: Filters = filters) {
    setLoading(true);
    setError("");
    setFilters(nextFilters);
    try {
      const response = await searchPublishedNews({
        q: nextFilters.q || undefined,
        category: nextFilters.category || undefined,
        year: nextFilters.year ? Number(nextFilters.year) : undefined,
        month: nextFilters.month ? Number(nextFilters.month) : undefined,
        page: nextPage,
        page_size: 12,
      });
      setResult(response);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "دریافت نتایج جست‌وجو انجام نشد.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([getPublicNewsCategories(), getPublicNewsArchive()])
      .then(([categoryRows, archiveRows]) => {
        if (!active) return;
        setCategories(categoryRows);
        setArchive(archiveRows);
      })
      .catch(() => {
        if (active) setError("دریافت دسته‌بندی‌ها یا آرشیو ممکن نشد.");
      })
      .finally(() => {
        if (active) setMetaLoading(false);
      });
    runSearch(1, { ...INITIAL_FILTERS, category: initialCategorySlug ?? "" });
    return () => {
      active = false;
    };
  }, [initialCategorySlug]);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void runSearch(1);
  }

  function clearFilters() {
    void runSearch(1, INITIAL_FILTERS);
  }

  function selectArchiveBucket(bucket: NewsArchiveBucket) {
    void runSearch(1, {
      q: "",
      category: "",
      year: String(bucket.year),
      month: String(bucket.month),
    });
  }

  return (
    <main className="site-shell browser-shell">
      <header className="browser-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">{mode === "archive" ? "Newspaper archive" : "News discovery"}</span>
        <h1>{initialCategorySlug ? (categories.find((category) => category.slug === initialCategorySlug)?.name ?? "دسته‌بندی خبرها") : mode === "archive" ? "آرشیو روزنامه" : "جست‌وجوی خبرها"}</h1>
        <p>
          جست‌وجو فقط در نسخه‌های منتشرشده انجام می‌شود. پیش‌نویس‌ها و اصلاحیه‌هایی که هنوز تأیید نشده‌اند
          در نتایج عمومی نمایش داده نمی‌شوند.
        </p>
      </header>

      <section className="browser-layout">
        <aside className="browser-sidebar">
          <div className="browser-sidebar-heading">
            <h2>آرشیو ماهانه</h2>
            <span>{archive.length} ماه</span>
          </div>
          {metaLoading ? (
            <p className="news-empty">در حال بارگذاری آرشیو...</p>
          ) : archive.length === 0 ? (
            <p className="news-empty">هنوز خبر منتشرشده‌ای در آرشیو وجود ندارد.</p>
          ) : (
            <div className="archive-list">
              {archive.map((bucket) => (
                <button
                  type="button"
                  key={bucket.year + "-" + bucket.month}
                  className={
                    filters.year === String(bucket.year) && filters.month === String(bucket.month)
                      ? "archive-item selected"
                      : "archive-item"
                  }
                  onClick={() => selectArchiveBucket(bucket)}
                >
                  <span>{MONTH_NAMES[bucket.month - 1]} {bucket.year}</span>
                  <small>{new Intl.NumberFormat("fa-IR").format(bucket.article_count)} خبر</small>
                </button>
              ))}
            </div>
          )}
          <a className="browser-sidebar-link" href="/search">همهٔ خبرها و جست‌وجو</a>
        </aside>

        <div className="browser-content">
          <section className="browser-filters">
            <form onSubmit={submitSearch}>
              <label className="browser-query-label">
                عبارت جست‌وجو
                <input
                  type="search"
                  value={filters.q}
                  maxLength={120}
                  onChange={(event) => setFilters({ ...filters, q: event.target.value })}
                  placeholder="عنوان، خلاصه یا متن خبر..."
                />
              </label>
              <div className="browser-filter-grid">
                <label>
                  دسته‌بندی
                  <select
                    value={filters.category}
                    onChange={(event) => setFilters({ ...filters, category: event.target.value })}
                  >
                    <option value="">همهٔ دسته‌ها</option>
                    {categories.map((category) => (
                      <option key={category.id} value={category.slug}>{category.name}</option>
                    ))}
                  </select>
                </label>
                <label>
                  سال انتشار
                  <select
                    value={filters.year}
                    onChange={(event) => setFilters({ ...filters, year: event.target.value, month: "" })}
                  >
                    <option value="">همهٔ سال‌ها</option>
                    {years.map((year) => <option key={year} value={year}>{year}</option>)}
                  </select>
                </label>
                <label>
                  ماه انتشار
                  <select
                    value={filters.month}
                    disabled={!filters.year}
                    onChange={(event) => setFilters({ ...filters, month: event.target.value })}
                  >
                    <option value="">همهٔ ماه‌ها</option>
                    {MONTH_NAMES.map((month, index) => (
                      <option key={month} value={index + 1}>{month}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="browser-filter-actions">
                <button className="newsroom-primary-button" type="submit" disabled={loading}>جست‌وجو</button>
                <button type="button" onClick={clearFilters} disabled={loading}>پاک‌کردن فیلترها</button>
              </div>
            </form>
          </section>

          <section className="browser-results" aria-live="polite">
            <div className="browser-results-heading">
              <h2>{filters.q || filters.category || filters.year ? "نتایج جست‌وجو" : "آخرین خبرهای منتشرشده"}</h2>
              {result && <span>{new Intl.NumberFormat("fa-IR").format(result.total)} نتیجه</span>}
            </div>
            {loading ? (
              <p className="news-empty">در حال جست‌وجوی خبرهای منتشرشده...</p>
            ) : error ? (
              <p className="news-error">{error}</p>
            ) : !result || result.items.length === 0 ? (
              <p className="news-empty">خبری با این معیارها پیدا نشد.</p>
            ) : (
              <>
                <div className="browser-news-list">
                  {result.items.map((item) => (
                    <article className="browser-news-card" key={item.id}>
                      <a href={"/news/" + item.slug}>
                        <span className="eyebrow">
                          {item.category_id ? categoryNames.get(item.category_id) ?? "خبر" : "عمومی"}
                        </span>
                        <h3>{item.title}</h3>
                        {item.subtitle && <h4>{item.subtitle}</h4>}
                        <p>{item.summary}</p>
                      </a>
                      <div className="browser-news-meta">
                        <time dateTime={item.published_at}>
                          {new Date(item.published_at).toLocaleDateString("fa-IR")}
                        </time>
                        <span>نسخهٔ منتشرشده {item.version_number}</span>
                        <a href={"/news/" + item.slug}>ادامهٔ خبر ←</a>
                      </div>
                    </article>
                  ))}
                </div>
                {result.page_count > 1 && (
                  <nav className="browser-pagination" aria-label="صفحه‌بندی نتایج">
                    <button
                      type="button"
                      disabled={loading || result.page <= 1}
                      onClick={() => void runSearch(result.page - 1)}
                    >
                      صفحهٔ قبل
                    </button>
                    <span>صفحه {new Intl.NumberFormat("fa-IR").format(result.page)} از {new Intl.NumberFormat("fa-IR").format(result.page_count)}</span>
                    <button
                      type="button"
                      disabled={loading || result.page >= result.page_count}
                      onClick={() => void runSearch(result.page + 1)}
                    >
                      صفحهٔ بعد
                    </button>
                  </nav>
                )}
              </>
            )}
          </section>
        </div>
      </section>
      <footer className="site-footer">
        <a className="footer-brand" href="/">دیدبان.</a>
        <p>آرشیو عمومی بر اساس نسخه‌های منتشرشده و قابل مشاهده برای مخاطب.</p>
      </footer>
    </main>
  );
}
