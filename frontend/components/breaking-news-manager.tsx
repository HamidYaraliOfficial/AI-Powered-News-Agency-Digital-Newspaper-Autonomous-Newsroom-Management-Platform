"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  BreakingNewsAdminItem,
  BreakingNewsCreateInput,
  BreakingNewsEventDto,
  BreakingNewsPriority,
  NewsSearchItem,
  createBreakingNews,
  deactivateBreakingNews,
  getBreakingNewsForAdmin,
  getBreakingNewsHistory,
  refreshAccessToken,
  searchPublishedNews,
  updateBreakingNews,
} from "@/lib/api";

const PRIORITIES: { value: BreakingNewsPriority; label: string }[] = [
  { value: "normal", label: "عادی" },
  { value: "important", label: "مهم" },
  { value: "urgent", label: "فوری" },
  { value: "critical", label: "بحرانی" },
];

type Draft = {
  article: NewsSearchItem | null;
  query: string;
  priority: BreakingNewsPriority;
  starts_at: string;
  ends_at: string;
  internal_note: string;
};

const EMPTY_DRAFT: Draft = {
  article: null,
  query: "",
  priority: "urgent",
  starts_at: "",
  ends_at: "",
  internal_note: "",
};

export function BreakingNewsManager() {
  const [items, setItems] = useState<BreakingNewsAdminItem[]>([]);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [results, setResults] = useState<NewsSearchItem[]>([]);
  const [historyByItem, setHistoryByItem] = useState<Record<string, BreakingNewsEventDto[]>>({});
  const [expandedHistoryId, setExpandedHistoryId] = useState<string | null>(null);
  const [historyLoadingId, setHistoryLoadingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function load() {
    await refreshAccessToken();
    const rows = await getBreakingNewsForAdmin();
    setItems(rows);
  }

  useEffect(() => {
    let active = true;
    load().catch((error: unknown) => {
      if (active) setMessage(error instanceof ApiError ? error.message : "دریافت اخبار فوری انجام نشد.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  function updateDraft<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function searchStories(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (draft.query.trim().length < 2) {
      setMessage("برای جست‌وجوی خبر حداقل دو نویسه وارد کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await searchPublishedNews({ q: draft.query.trim(), page: 1, page_size: 10 });
      setResults(result.items);
      if (!result.items.length) setMessage("خبر منتشرشده‌ای با این عبارت پیدا نشد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "جست‌وجوی خبر انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft.article) {
      setMessage("ابتدا یک خبر منتشرشده انتخاب کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    const payload: BreakingNewsCreateInput = {
      article_id: draft.article.id,
      priority: draft.priority,
      starts_at: draft.starts_at ? new Date(draft.starts_at).toISOString() : null,
      ends_at: draft.ends_at ? new Date(draft.ends_at).toISOString() : null,
      internal_note: draft.internal_note.trim() || null,
    };
    try {
      await createBreakingNews(payload);
      setDraft(EMPTY_DRAFT);
      setResults([]);
      await load();
      setMessage("خبر فوری زمان‌بندی و ثبت شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ثبت خبر فوری انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function changeItem(item: BreakingNewsAdminItem, changes: Parameters<typeof updateBreakingNews>[1]) {
    setBusy(true);
    setMessage("");
    try {
      await updateBreakingNews(item.id, changes);
      await load();
      setMessage("تنظیم خبر فوری به‌روزرسانی شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "به‌روزرسانی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function toggleHistory(itemId: string) {
    if (expandedHistoryId === itemId) {
      setExpandedHistoryId(null);
      return;
    }
    setExpandedHistoryId(itemId);
    if (historyByItem[itemId]) return;
    setHistoryLoadingId(itemId);
    try {
      const events = await getBreakingNewsHistory(itemId);
      setHistoryByItem((current) => ({ ...current, [itemId]: events }));
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "دریافت تاریخچهٔ خبر فوری انجام نشد.");
      setExpandedHistoryId(null);
    } finally {
      setHistoryLoadingId(null);
    }
  }

  async function removeItem(item: BreakingNewsAdminItem) {
    setBusy(true);
    setMessage("");
    try {
      await deactivateBreakingNews(item.id);
      await load();
      setMessage("خبر از نوار عمومی خارج شد؛ سابقه آن حفظ شده است.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "غیرفعال‌سازی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری اخبار فوری...</p></main>;

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Breaking news desk</span>
        <h1>مدیریت اخبار فوری</h1>
        <p>خبر منتشرشده را انتخاب کنید، سطح فوریت و بازهٔ نمایش را تعیین کنید و نوار عمومی را کنترل کنید.</p>
        <div className="ai-safety-banner">
          <strong>قید انتشار</strong>
          <span>فقط خبر دارای نسخهٔ منتشرشده وارد نوار عمومی می‌شود. خبرهای پیش‌نویس یا در انتظار تأیید رد می‌شوند.</span>
        </div>
      </header>
      {message && <p className="newsroom-message" role="status">{message}</p>}
      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Create alert</span><h2>افزودن خبر فوری</h2></div></div>
        <form className="newsroom-form" onSubmit={submit}>
          <div className="breaking-story-search">
            <input value={draft.query} onChange={(event) => updateDraft("query", event.target.value)} placeholder="عبارت جست‌وجو در خبرهای منتشرشده" />
            <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void searchStories()}>جست‌وجو</button>
          </div>
          {results.length > 0 && (
            <div className="breaking-candidates">
              {results.map((story) => (
                <button key={story.id} type="button" disabled={busy} className={draft.article?.id === story.id ? "selected" : ""} onClick={() => updateDraft("article", story)}>
                  <strong>{story.title}</strong><small>{story.slug} · {story.content_type}</small>
                </button>
              ))}
            </div>
          )}
          {draft.article && <div className="breaking-selected-story"><strong>خبر انتخاب‌شده:</strong> {draft.article.title}<button type="button" onClick={() => updateDraft("article", null)}>حذف انتخاب</button></div>}
          <div className="newsroom-form-grid">
            <label>اولویت
              <select value={draft.priority} onChange={(event) => updateDraft("priority", event.target.value as BreakingNewsPriority)}>
                {PRIORITIES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label>شروع نمایش
              <input type="datetime-local" value={draft.starts_at} onChange={(event) => updateDraft("starts_at", event.target.value)} />
            </label>
            <label>پایان نمایش
              <input type="datetime-local" value={draft.ends_at} onChange={(event) => updateDraft("ends_at", event.target.value)} />
            </label>
            <label className="full-span">یادداشت داخلی
              <input maxLength={500} value={draft.internal_note} onChange={(event) => updateDraft("internal_note", event.target.value)} placeholder="برای تیم تحریریه؛ عمومی نمی‌شود" />
            </label>
          </div>
          <button type="submit" className="newsroom-primary-button" disabled={busy || !draft.article}>{busy ? "در حال ثبت..." : "ثبت و زمان‌بندی خبر فوری"}</button>
        </form>
        {results.length === 0 && draft.query.length > 0 ? <p className="news-empty">برای انتخاب خبر، عبارت را وارد و جست‌وجو را اجرا کنید.</p> : null}
      </section>
      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Current and scheduled alerts</span><h2>سوابق خبر فوری</h2></div><span className="newsroom-count">{items.length} مورد</span></div>
        {items.length === 0 ? <p className="news-empty">هنوز خبر فوری ثبت نشده است.</p> : (
          <div className="breaking-admin-list">
            {items.map((item) => (
              <article className="breaking-admin-row" key={item.id}>
                <div className="breaking-admin-copy">
                  <strong>{item.article_title}</strong>
                  <span>{item.article_slug}</span>
                  <small>{new Date(item.starts_at).toLocaleString("fa-IR")} – {item.ends_at ? new Date(item.ends_at).toLocaleString("fa-IR") : "بدون پایان"}</small>
                  {item.internal_note && <small>یادداشت: {item.internal_note}</small>}
                  <span className={item.is_active ? "session-active" : "session-revoked"}>{item.is_active ? "فعال / زمان‌بندی‌شده" : "غیرفعال"}</span>
                </div>
                <div className="breaking-admin-actions">
                  <select value={item.priority} disabled={busy} onChange={(event) => void changeItem(item, { priority: event.target.value as BreakingNewsPriority })}>
                    {PRIORITIES.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
                  </select>
                  <button type="button" className="session-revoke-button" disabled={busy || !item.is_active} onClick={() => void removeItem(item)}>غیرفعال‌سازی</button>
                  <a className="session-revoke-button" href={"/newsroom/assignments?article_slug=" + encodeURIComponent(item.article_slug)}>ارجاع سریع به خبرنگار</a>
                  <button
                    type="button"
                    className="session-revoke-button"
                    disabled={busy || historyLoadingId === item.id}
                    aria-expanded={expandedHistoryId === item.id}
                    onClick={() => void toggleHistory(item.id)}
                  >{historyLoadingId === item.id ? "در حال دریافت..." : expandedHistoryId === item.id ? "بستن تاریخچه" : "تاریخچه"}</button>
                </div>
                {expandedHistoryId === item.id && (
                  <div className="breaking-history" aria-label="تاریخچه تغییرات خبر فوری">
                    {(historyByItem[item.id] ?? []).length === 0 ? (
                      <small>هنوز رویدادی ثبت نشده است.</small>
                    ) : (historyByItem[item.id] ?? []).map((event) => (
                      <div className="breaking-history-event" key={event.id}>
                        <strong>{event.event_type === "created" ? "ثبت اولیه" : event.event_type === "updated" ? "ویرایش" : "غیرفعال‌سازی"}</strong>
                        <small>{new Date(event.created_at).toLocaleString("fa-IR")} · {event.actor_email ?? "حساب حذف‌شده"}</small>
                        {event.before_state && event.after_state && (
                          <small>اولویت: {String(event.before_state.priority ?? "—")} ← {String(event.after_state.priority ?? "—")}</small>
                        )}
                        {event.reason && <small>یادداشت/دلیل: {event.reason}</small>}
                      </div>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
