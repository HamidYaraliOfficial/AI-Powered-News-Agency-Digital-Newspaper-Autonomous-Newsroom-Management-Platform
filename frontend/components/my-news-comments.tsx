"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  NewsCommentMine,
  appealNewsComment,
  editNewsComment,
  getMyNewsComments,
  refreshAccessToken,
} from "@/lib/api";

const STATUS_LABELS: Record<NewsCommentMine["status"], string> = {
  pending: "در انتظار بررسی",
  approved: "منتشرشده",
  rejected: "ردشده",
  hidden: "پنهان‌شده",
  reported: "در انتظار بررسی گزارش",
  spam: "هرزنامه",
};

function formatDate(value: string) {
  return new Date(value).toLocaleString("fa-IR");
}

export function MyNewsComments() {
  const [items, setItems] = useState<NewsCommentMine[]>([]);
  const [total, setTotal] = useState(0);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");
  const [appealId, setAppealId] = useState<string | null>(null);
  const [appealReason, setAppealReason] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load(nextPage = 1) {
    await refreshAccessToken();
    const result = await getMyNewsComments(nextPage, 30);
    setItems(result.items);
    setTotal(result.total);
    setPage(nextPage);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await load();
      } catch (reason) {
        if (active) setError(reason instanceof ApiError
          ? reason.message
          : "دریافت دیدگاه‌های شما انجام نشد.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, []);

  function beginEdit(item: NewsCommentMine) {
    setEditingId(item.id);
    setEditContent(item.content);
    setAppealId(null);
    setError("");
    setNotice("");
  }

  async function saveEdit(item: NewsCommentMine) {
    if (editContent.trim().length < 3) {
      setError("متن دیدگاه باید حداقل سه نویسه داشته باشد.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await editNewsComment(item.id, editContent.trim());
      setEditingId(null);
      setEditContent("");
      setNotice(item.status === "approved"
        ? "دیدگاه ویرایش شد و برای نمایش مجدد به صف تأیید تحریریه بازگشت."
        : "ویرایش دیدگاه ذخیره شد.");
      await load(page);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ویرایش دیدگاه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function submitAppeal(item: NewsCommentMine) {
    if (appealReason.trim().length < 20) {
      setError("شرح اعتراض باید حداقل ۲۰ نویسه داشته باشد.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await appealNewsComment(item.id, appealReason.trim());
      setAppealId(null);
      setAppealReason("");
      setNotice("اعتراض ثبت شد و برای رسیدگی مستقل به ناظر تحریریه ارجاع شد.");
      await load(page);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت اعتراض انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell my-news-comments">
      <header className="browser-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Reader account · My activity</span>
        <h1>دیدگاه‌های من</h1>
        <p>وضعیت بررسی دیدگاه‌ها، دلیل تصمیم ناظر، امکان اصلاح و مسیر اعتراض در این صفحه ثبت می‌شود.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Your comments</span><h2>تاریخچهٔ دیدگاه‌ها</h2></div>
          <span className="my-comments-total">{new Intl.NumberFormat("fa-IR").format(total)} دیدگاه</span>
        </div>

        {loading ? (
          <p className="news-empty">در حال بارگذاری...</p>
        ) : items.length === 0 ? (
          <p className="news-empty">هنوز دیدگاهی ثبت نکرده‌اید.</p>
        ) : (
          <div className="my-comments-list">
            {items.map((item) => (
              <article className="my-comment-card" key={item.id}>
                <div className="my-comment-header">
                  <div>
                    <a href={"/news/" + encodeURIComponent(item.article_slug)}>{item.article_title}</a>
                    <small>{formatDate(item.created_at)}{item.edited_at ? " · ویرایش " + formatDate(item.edited_at) : ""}</small>
                  </div>
                  <span className={"comment-moderation-status status-" + item.status}>{STATUS_LABELS[item.status]}</span>
                </div>
                <p className="my-comment-content">{item.content}</p>
                {item.moderation_reason && (
                  <div className="my-comment-reason"><strong>دلیل ثبت‌شده:</strong> {item.moderation_reason}</div>
                )}
                {item.report_count > 0 && (
                  <small className="my-comment-report-count">{item.report_count} گزارش باز یا ثبت‌شده</small>
                )}

                {editingId === item.id ? (
                  <div className="my-comment-action-form">
                    <label>ویرایش دیدگاه
                      <textarea rows={4} maxLength={3000} value={editContent} onChange={(event) => setEditContent(event.target.value)} />
                    </label>
                    <div className="comment-moderation-actions">
                      <button type="button" disabled={busy || editContent.trim().length < 3} onClick={() => void saveEdit(item)}>ذخیرهٔ ویرایش</button>
                      <button type="button" disabled={busy} onClick={() => setEditingId(null)}>انصراف</button>
                    </div>
                    {item.status === "approved" && <small>با ویرایش دیدگاه تأییدشده، وضعیت آن به «در انتظار بررسی» تغییر می‌کند.</small>}
                  </div>
                ) : appealId === item.id ? (
                  <div className="my-comment-action-form">
                    <label>شرح اعتراض
                      <textarea rows={4} maxLength={1200} value={appealReason} onChange={(event) => setAppealReason(event.target.value)}
                        placeholder="توضیح دهید چرا با تصمیم ثبت‌شده مخالف هستید و درخواست چه بازبینی‌ای دارید." />
                    </label>
                    <div className="comment-moderation-actions">
                      <button type="button" disabled={busy || appealReason.trim().length < 20} onClick={() => void submitAppeal(item)}>ثبت اعتراض</button>
                      <button type="button" disabled={busy} onClick={() => setAppealId(null)}>انصراف</button>
                    </div>
                  </div>
                ) : (
                  <div className="comment-moderation-actions">
                    {(item.status === "pending" || item.status === "approved") && (
                      <button type="button" disabled={busy} onClick={() => beginEdit(item)}>ویرایش دیدگاه</button>
                    )}
                    {["rejected", "hidden", "reported", "spam"].includes(item.status) && (
                      <button type="button" disabled={busy} onClick={() => {
                        setAppealId(item.id);
                        setEditingId(null);
                        setAppealReason("");
                        setError("");
                      }}>ثبت اعتراض</button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
        {total > 30 && (
          <div className="my-comments-pagination">
            <button type="button" disabled={busy || loading || page <= 1} onClick={() => void load(page - 1)}>صفحهٔ قبل</button>
            <span>صفحهٔ {new Intl.NumberFormat("fa-IR").format(page)}</span>
            <button type="button" disabled={busy || loading || page * 30 >= total} onClick={() => void load(page + 1)}>صفحهٔ بعد</button>
          </div>
        )}
      </section>
    </main>
  );
}
