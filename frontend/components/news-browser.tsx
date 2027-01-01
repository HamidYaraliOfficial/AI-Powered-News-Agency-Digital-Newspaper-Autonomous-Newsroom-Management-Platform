"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  NewsArchiveBucket,
  NewsCategoryItem,
  NewsSearchResult,
  NewsSearchSuggestion,
  NewsTag,
  ReporterPublicListItem,
  getPublicNewsArchive,
  getPublicNewsCategories,
  getPublicNewsSearchSuggestions,
  getPublicNewsTags,
  getPublicReporterDirectory,
  searchPublishedNews,
} from "@/lib/api";

type BrowserMode = "search" | "archive";
type Filters = {
  q: string;
  category: string;
  author_slug: string;
  tag: string;
  content_type: string;
  from_date: string;
  to_date: string;
  year: string;
  month: string;
  sort_by: "date" | "title" | "relevance";
  sort_order: "asc" | "desc";
};

const MONTH_NAMES = [
  "ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن",
  "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر",
];

const CONTENT_TYPES = [
  ["news", "خبر"],
  ["report", "گزارش"],
  ["analysis", "تحلیل"],
  ["opinion", "یادداشت و دیدگاه"],
  ["interview", "مصاحبه"],
  ["feature", "گزارش ویژه"],
  ["investigative", "گزارش تحقیقی"],
  ["photo_gallery", "گزارش تصویری"],
  ["video", "ویدئو"],
  ["podcast", "پادکست"],
  ["announcement", "اطلاعیه"],
  ["newsletter", "خبرنامه"],
] as const;

const CONTENT_TYPE_LABELS = Object.fromEntries(CONTENT_TYPES) as Record<string, string>;

const INITIAL_FILTERS: Filters = {
  q: "",
  category: "",
  author_slug: "",
  tag: "",
  content_type: "",
  from_date: "",
  to_date: "",
  year: "",
  month: "",
  sort_by: "date",
  sort_order: "desc",
};

export function NewsBrowser({ mode, initialCategorySlug, initialTagSlug }: { mode: BrowserMode; initialCategorySlug?: string; initialTagSlug?: string }) {
  const [filters, setFilters] = useState<Filters>(() => ({
    ...INITIAL_FILTERS,
    category: initialCategorySlug ?? "",
    tag: initialTagSlug ?? "",
  }));
  const [categories, setCategories] = useState<NewsCategoryItem[]>([]);
  const [reporters, setReporters] = useState<ReporterPublicListItem[]>([]);
  const [tags, setTags] = useState<NewsTag[]>([]);
  const [archive, setArchive] = useState<NewsArchiveBucket[]>([]);
  const [result, setResult] = useState<NewsSearchResult | null>(null);
  const [suggestions, setSuggestions] = useState<NewsSearchSuggestion[]>([]);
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
        author_slug: nextFilters.author_slug || undefined,
        tag: nextFilters.tag || undefined,
        content_type: nextFilters.content_type || undefined,
        from_date: nextFilters.from_date || undefined,
        to_date: nextFilters.to_date || undefined,
        year: nextFilters.year ? Number(nextFilters.year) : undefined,
        month: nextFilters.month ? Number(nextFilters.month) : undefined,
        sort_by: nextFilters.sort_by,
        sort_order: nextFilters.sort_order,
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
    Promise.all([
      getPublicNewsCategories(),
      getPublicNewsArchive(),
      getPublicNewsTags(),
      getPublicReporterDirectory(),
    ])
      .then(([categoryRows, archiveRows, tagRows, reporterRows]) => {
        if (!active) return;
        setCategories(categoryRows);
        setArchive(archiveRows);
        setTags(tagRows);
        setReporters(reporterRows);
      })
      .catch(() => {
        if (active) setError("دریافت دسته‌بندی‌ها، برچسب‌ها یا آرشیو ممکن نشد.");
      })
      .finally(() => {
        if (active) setMetaLoading(false);
      });
    runSearch(1, { ...INITIAL_FILTERS, category: initialCategorySlug ?? "", tag: initialTagSlug ?? "" });
    return () => { active = false; };
  }, [initialCategorySlug, initialTagSlug]);

  useEffect(() => {
    const query = filters.q.trim();
    if (query.length < 2) {
      setSuggestions([]);
      return;
    }
    let active = true;
    const timeout = window.setTimeout(() => {
      getPublicNewsSearchSuggestions(query)
        .then((rows) => { if (active) setSuggestions(rows); })
        .catch(() => { if (active) setSuggestions([]); });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [filters.q]);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void runSearch(1);
    setSuggestions([]);
  }

  function clearFilters() {
    void runSearch(1, { ...INITIAL_FILTERS, category: initialCategorySlug ?? "", tag: initialTagSlug ?? "" });
  }

  function selectArchiveBucket(bucket: NewsArchiveBucket) {
    void runSearch(1, {
      ...INITIAL_FILTERS,
      year: String(bucket.year),
      month: String(bucket.month),
    });
  }

  function useSuggestion(value: string) {
    const next = { ...filters, q: value };
    setSuggestions([]);
    void runSearch(1, next);
  }

  const hasActiveFilters = Boolean(
    filters.q || filters.category || filters.author_slug || filters.tag ||
    filters.content_type || filters.from_date || filters.to_date || filters.year || filters.month,
  );

  return (
    <main className="site-shell browser-shell">
      <header className="browser-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">{mode === "archive" ? "Newspaper archive" : "News discovery"}</span>
        <h1>{initialTagSlug ? (tags.find((tag) => tag.slug === initialTagSlug)?.name ?? "برچسب خبرها") : initialCategorySlug ? (categories.find((category) => category.slug === initialCategorySlug)?.name ?? "دسته‌بندی خبرها") : mode === "archive" ? "آرشیو روزنامه" : "جست‌وجوی خبرها"}</h1>
        <p>
          جست‌وجو بر اساس تیتر، متن، نویسنده، دسته‌بندی، برچسب، نوع محتوا و تاریخ انجام می‌شود.
          فقط نسخه‌های منتشرشده در دسترس عموم قرار می‌گیرند.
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
                  className={filters.year === String(bucket.year) && filters.month === String(bucket.month) ? "archive-item selected" : "archive-item"}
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
                  aria-describedby="news-search-help"
                />
                <small id="news-search-help">پیشنهاد عنوان‌ها هنگام تایپ نمایش داده می‌شود.</small>
              </label>
              {suggestions.length > 0 && (
                <div className="news-search-autocomplete" role="listbox" aria-label="پیشنهادهای جست‌وجو">
                  {suggestions.map((item) => (
                    <button type="button" key={item.slug} onClick={() => useSuggestion(item.title)}>
                      <strong>{item.title}</strong>
                      <small>{new Date(item.published_at).toLocaleDateString("fa-IR")}</small>
                    </button>
                  ))}
                </div>
              )}
              <div className="browser-filter-grid">
                <label>
                  دسته‌بندی
                  <select value={filters.category} onChange={(event) => setFilters({ ...filters, category: event.target.value })}>
                    <option value="">همهٔ دسته‌ها</option>
                    {categories.map((category) => <option key={category.id} value={category.slug}>{category.name}</option>)}
                  </select>
                </label>
                <label>
                  نوع محتوا
                  <select value={filters.content_type} onChange={(event) => setFilters({ ...filters, content_type: event.target.value })}>
                    <option value="">همهٔ انواع محتوا</option>
                    {CONTENT_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </label>
                <label>
                  برچسب
                  <select value={filters.tag} onChange={(event) => setFilters({ ...filters, tag: event.target.value })}>
                    <option value="">همهٔ برچسب‌ها</option>
                    {tags.map((tag) => <option key={tag.id} value={tag.slug}>{tag.name}</option>)}
                  </select>
                </label>
                <label>
                  نویسنده / خبرنگار
                  <select value={filters.author_slug} onChange={(event) => setFilters({ ...filters, author_slug: event.target.value })}>
                    <option value="">همهٔ نویسندگان</option>
                    {reporters.map((reporter) => (
                      <option key={reporter.slug} value={reporter.slug}>
                        {reporter.display_name}{reporter.job_title ? " · " + reporter.job_title : ""}
                      </option>
                    ))}
                  </select>
                  <small>فقط پروفایل‌های عمومی تأییدشده در این فهرست قرار می‌گیرند.</small>
                </label>
                <label>
                  از تاریخ انتشار
                  <input type="date" value={filters.from_date} onChange={(event) => setFilters({ ...filters, from_date: event.target.value })} />
                </label>
                <label>
                  تا تاریخ انتشار
                  <input type="date" value={filters.to_date} onChange={(event) => setFilters({ ...filters, to_date: event.target.value })} />
                </label>
                <label>
                  سال انتشار
                  <select value={filters.year} onChange={(event) => setFilters({ ...filters, year: event.target.value, month: "" })}>
                    <option value="">همهٔ سال‌ها</option>
                    {years.map((year) => <option key={year} value={year}>{year}</option>)}
                  </select>
                </label>
                <label>
                  ماه انتشار
                  <select value={filters.month} disabled={!filters.year} onChange={(event) => setFilters({ ...filters, month: event.target.value })}>
                    <option value="">همهٔ ماه‌ها</option>
                    {MONTH_NAMES.map((month, index) => <option key={month} value={index + 1}>{month}</option>)}
                  </select>
                </label>
                <label>
                  مرتب‌سازی
                  <select value={filters.sort_by} onChange={(event) => setFilters({ ...filters, sort_by: event.target.value as Filters["sort_by"] })}>
                    <option value="date">تاریخ انتشار</option>
                    <option value="title">عنوان</option>
                    <option value="relevance">ارتباط با عبارت</option>
                  </select>
                </label>
                <label>
                  جهت مرتب‌سازی
                  <select value={filters.sort_order} onChange={(event) => setFilters({ ...filters, sort_order: event.target.value as Filters["sort_order"] })}>
                    <option value="desc">نزولی</option>
                    <option value="asc">صعودی</option>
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
              <h2>{hasActiveFilters ? "نتایج جست‌وجو" : "آخرین خبرهای منتشرشده"}</h2>
              {result && <span>{new Intl.NumberFormat("fa-IR").format(result.total)} نتیجه</span>}
            </div>
            {loading ? (
              <p className="news-empty">در حال جست‌وجوی خبرهای منتشرشده...</p>
            ) : error ? (
              <p className="news-error">{error}</p>
            ) : !result || result.items.length === 0 ? (
              <>
                <p className="news-empty">خبری با این معیارها پیدا نشد.</p>
                {result?.suggestions?.length ? (
                  <div className="search-correction-suggestions">
                    <strong>شاید منظورتان این عبارت بوده است:</strong>
                    {result.suggestions.map((value) => (
                      <button type="button" key={value} onClick={() => useSuggestion(value)}>{value}</button>
                    ))}
                  </div>
                ) : null}
              </>
            ) : (
              <>
                <div className="browser-news-list">
                  {result.items.map((item) => (
                    <article className="browser-news-card" key={item.id}>
                      <a href={"/news/" + item.slug}>
                        <span className="eyebrow">
                          {item.category_id ? categoryNames.get(item.category_id) ?? "خبر" : "عمومی"}
                          {" · " + (CONTENT_TYPE_LABELS[item.content_type] ?? item.content_type)}
                        </span>
                        <h3>{item.title}</h3>
                        {item.subtitle && <h4>{item.subtitle}</h4>}
                        <p>{item.summary}</p>
                      </a>
                      {item.tags.length > 0 && (
                        <div className="browser-news-tags">
                          {item.tags.map((tag) => (
                            <a key={tag.id} href={"/tag/" + encodeURIComponent(tag.slug)}>
                              #{tag.name}
                            </a>
                          ))}
                        </div>
                      )}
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
                    <button type="button" disabled={loading || result.page <= 1} onClick={() => void runSearch(result.page - 1)}>
                      صفحهٔ قبل
                    </button>
                    <span>صفحه {new Intl.NumberFormat("fa-IR").format(result.page)} از {new Intl.NumberFormat("fa-IR").format(result.page_count)}</span>
                    <button type="button" disabled={loading || result.page >= result.page_count} onClick={() => void runSearch(result.page + 1)}>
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
