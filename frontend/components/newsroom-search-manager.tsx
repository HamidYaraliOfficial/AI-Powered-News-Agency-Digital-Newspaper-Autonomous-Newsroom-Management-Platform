"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  NewsAdminSearchItem,
  NewsAdminSearchResult,
  NewsCategoryItem,
  NewsTag,
  getPublicNewsCategories,
  getPublicNewsTags,
  refreshAccessToken,
  searchNewsroomRecords,
} from "@/lib/api";

const STATUS_OPTIONS = [
  ["draft", "پیش‌نویس"],
  ["submitted", "ارسال‌شده"],
  ["initial_review", "بررسی اولیه"],
  ["editing", "در حال ویرایش"],
  ["fact_checking", "راستی‌آزمایی"],
  ["legal_review", "بررسی حقوقی"],
  ["section_approval", "تأیید دبیر سرویس"],
  ["chief_editor_review", "بررسی سردبیر"],
  ["final_approval", "تأیید نهایی"],
  ["scheduled", "زمان‌بندی‌شده"],
  ["published", "منتشرشده"],
  ["revision_required", "نیازمند اصلاح"],
  ["rejected", "ردشده"],
  ["on_hold", "متوقف"],
  ["needs_evidence", "نیازمند شواهد"],
  ["suspended", "تعلیق‌شده"],
  ["retracted", "پس‌گرفته‌شده"],
  ["archived", "بایگانی‌شده"],
  ["correction_draft", "پیش‌نویس اصلاحیه"],
  ["correction_submitted", "اصلاحیه ارسال‌شده"],
  ["correction_approved", "اصلاحیه تأییدشده"],
  ["correction_revision_required", "اصلاحیه نیازمند بازبینی"],
  ["correction_rejected", "اصلاحیه ردشده"],
] as const;

const CONTENT_TYPES = [
  ["news", "خبر"],
  ["report", "گزارش"],
  ["analysis", "تحلیل"],
  ["opinion", "یادداشت"],
  ["interview", "مصاحبه"],
  ["feature", "گزارش ویژه"],
  ["investigative", "تحقیقی"],
  ["photo_gallery", "گزارش تصویری"],
  ["video", "ویدئو"],
  ["podcast", "پادکست"],
  ["announcement", "اطلاعیه"],
  ["newsletter", "خبرنامه"],
] as const;

type ManagerFilters = {
  q: string;
  status_filter: string;
  category: string;
  author_id: string;
  content_type: string;
  tag: string;
  from_date: string;
  to_date: string;
};

const INITIAL_FILTERS: ManagerFilters = {
  q: "",
  status_filter: "",
  category: "",
  author_id: "",
  content_type: "",
  tag: "",
  from_date: "",
  to_date: "",
};

const STATUS_LABELS = Object.fromEntries(STATUS_OPTIONS) as Record<string, string>;
const TYPE_LABELS = Object.fromEntries(CONTENT_TYPES) as Record<string, string>;

export function NewsroomSearchManager() {
  const [filters, setFilters] = useState<ManagerFilters>(INITIAL_FILTERS);
  const [categories, setCategories] = useState<NewsCategoryItem[]>([]);
  const [tags, setTags] = useState<NewsTag[]>([]);
  const [results, setResults] = useState<NewsAdminSearchResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [authorized, setAuthorized] = useState(false);
  const [message, setMessage] = useState("");

  async function loadMetadata() {
    await refreshAccessToken();
    const [categoryRows, tagRows] = await Promise.all([getPublicNewsCategories(), getPublicNewsTags()]);
    setCategories(categoryRows);
    setTags(tagRows);
    setAuthorized(true);
  }

  async function runSearch(page = 1, nextFilters = filters) {
    setBusy(true);
    setMessage("");
    setFilters(nextFilters);
    try {
      const result = await searchNewsroomRecords({
        q: nextFilters.q || undefined,
        status_filter: nextFilters.status_filter || undefined,
        category: nextFilters.category || undefined,
        author_id: nextFilters.author_id || undefined,
        content_type: nextFilters.content_type || undefined,
        tag: nextFilters.tag || undefined,
        from_date: nextFilters.from_date || undefined,
        to_date: nextFilters.to_date || undefined,
        page,
        page_size: 20,
      });
      setResults(result);
    } catch (error) {
      setResults(null);
      setMessage(error instanceof ApiError
        ? error.message
        : "جست‌وجوی پرونده‌های تحریریه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([loadMetadata(), searchNewsroomRecords({ page: 1, page_size: 20 })])
      .then(([, result]) => { if (active) setResults(result); })
      .catch((error: unknown) => {
        if (active) {
          setAuthorized(false);
          setMessage(error instanceof ApiError && error.status === 403
            ? "دسترسی دبیر سرویس، سردبیر یا مدیر کل لازم است."
            : error instanceof Error ? error.message : "بارگذاری جست‌وجوی داخلی انجام نشد.");
        }
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void runSearch(1);
  }

  function updateField<K extends keyof ManagerFilters>(key: K, value: ManagerFilters[K]) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  function openRecord(record: NewsAdminSearchItem) {
    if (record.status === "published" || record.published_version_number !== null) {
      window.location.assign("/news/" + record.slug);
      return;
    }
    setMessage("این پرونده هنوز نسخهٔ عمومی ندارد. شناسهٔ پرونده: " + record.id);
  }

  if (loading) return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری آرشیو داخلی...</p></main>;

  if (!authorized) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <section className="newsroom-empty">
          <h1>دسترسی داخلی لازم است</h1>
          <p>{message || "برای جست‌وجوی پرونده‌های داخلی وارد حساب مجاز شوید."}</p>
          <a className="newsroom-primary-link" href="/login">ورود</a>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Editorial archive · Internal search</span>
        <h1>جست‌وجوی داخلی خبرگزاری</h1>
        <p>پرونده‌های خبری را با وضعیت گردش کار، نویسنده، دسته‌بندی، برچسب، نوع محتوا و تاریخ به‌صورت مجاز جست‌وجو کنید.</p>
        <div className="ai-safety-banner">
          <strong>حریم دادهٔ تحریریه</strong>
          <span>این صفحه فقط برای نقش‌های مجاز است. داده‌های پیش‌نویس و وضعیت‌های داخلی از API عمومی قابل دریافت نیستند.</span>
        </div>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      <section className="newsroom-panel">
        <form className="newsroom-form" onSubmit={submit}>
          <div className="newsroom-form-grid">
            <label className="full-span">جست‌وجو در تیتر و متن
              <input value={filters.q} maxLength={120} onChange={(event) => updateField("q", event.target.value)} placeholder="عبارت جست‌وجو..." />
            </label>
            <label>وضعیت گردش کار
              <select value={filters.status_filter} onChange={(event) => updateField("status_filter", event.target.value)}>
                <option value="">همهٔ وضعیت‌ها</option>
                {STATUS_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label>دسته‌بندی
              <select value={filters.category} onChange={(event) => updateField("category", event.target.value)}>
                <option value="">همهٔ دسته‌ها</option>
                {categories.map((category) => <option key={category.id} value={category.slug}>{category.name}</option>)}
              </select>
            </label>
            <label>نوع محتوا
              <select value={filters.content_type} onChange={(event) => updateField("content_type", event.target.value)}>
                <option value="">همهٔ انواع محتوا</option>
                {CONTENT_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label>برچسب
              <select value={filters.tag} onChange={(event) => updateField("tag", event.target.value)}>
                <option value="">همهٔ برچسب‌ها</option>
                {tags.map((tag) => <option key={tag.id} value={tag.slug}>{tag.name}</option>)}
              </select>
            </label>
            <label>شناسه خبرنگار
              <input dir="ltr" value={filters.author_id} onChange={(event) => updateField("author_id", event.target.value.trim())} placeholder="UUID خبرنگار" />
            </label>
            <label>از تاریخ آخرین تغییر
              <input type="date" value={filters.from_date} onChange={(event) => updateField("from_date", event.target.value)} />
            </label>
            <label>تا تاریخ آخرین تغییر
              <input type="date" value={filters.to_date} onChange={(event) => updateField("to_date", event.target.value)} />
            </label>
          </div>
          <div className="newsroom-form-actions">
            <button type="submit" className="newsroom-primary-button" disabled={busy}>{busy ? "در حال جست‌وجو..." : "جست‌وجوی پرونده‌ها"}</button>
            <button type="button" className="auth-secondary-action" disabled={busy} onClick={() => void runSearch(1, INITIAL_FILTERS)}>پاک‌کردن فیلترها</button>
          </div>
        </form>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Internal records</span><h2>نتایج جست‌وجو</h2></div>
          <span className="newsroom-count">{results?.total ?? 0} پرونده</span>
        </div>
        {busy ? <p className="news-empty">در حال دریافت پرونده‌ها...</p> : !results || results.items.length === 0 ? (
          <p className="news-empty">پرونده‌ای با این معیارها پیدا نشد.</p>
        ) : (
          <div className="newsroom-search-results">
            {results.items.map((record) => (
              <article className="newsroom-search-record" key={record.id}>
                <div>
                  <span className="eyebrow">{TYPE_LABELS[record.content_type] ?? record.content_type} · {record.slug}</span>
                  <h3>{record.title}</h3>
                  <p>{record.tags.map((tag) => "#" + tag.name).join(" · ") || "بدون برچسب"}</p>
                  <small>نویسنده: {record.author_user_id} · نسخه فعلی: {record.current_version_number} · نسخه منتشرشده: {record.published_version_number ?? "ندارد"}</small>
                  <small>آخرین تغییر: {new Date(record.updated_at).toLocaleString("fa-IR")}</small>
                </div>
                <div className="newsroom-search-record-actions">
                  <span className="session-active">{STATUS_LABELS[record.status] ?? record.status}</span>
                  <button type="button" className="session-revoke-button" onClick={() => openRecord(record)}>بازکردن</button>
                </div>
              </article>
            ))}
          </div>
        )}
        {results && results.page_count > 1 && (
          <nav className="browser-pagination" aria-label="صفحه‌بندی آرشیو داخلی">
            <button type="button" disabled={busy || results.page <= 1} onClick={() => void runSearch(results.page - 1)}>صفحهٔ قبل</button>
            <span>صفحه {results.page} از {results.page_count}</span>
            <button type="button" disabled={busy || results.page >= results.page_count} onClick={() => void runSearch(results.page + 1)}>صفحهٔ بعد</button>
          </nav>
        )}
      </section>
    </main>
  );
}
