"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  NewsCommentPublicItem,
  createNewsComment,
  getPublicNewsComments,
  refreshAccessToken,
  reportNewsComment,
} from "@/lib/api";

const PAGE_SIZE = 20;

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("fa-IR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function NewsComments({ slug }: { slug: string }) {
  const [comments, setComments] = useState<NewsCommentPublicItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [signedIn, setSignedIn] = useState(false);
  const [content, setContent] = useState("");
  const [parent, setParent] = useState<NewsCommentPublicItem | null>(null);
  const [reportingCommentId, setReportingCommentId] = useState<string | null>(null);
  const [reportReason, setReportReason] = useState<"spam" | "abuse" | "threat" | "privacy" | "misinformation" | "other">("other");
  const [reportDetails, setReportDetails] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function loadComments(nextPage = 1, append = false) {
    const result = await getPublicNewsComments(slug, nextPage, PAGE_SIZE);
    setComments((previous) => append ? [...previous, ...result.items] : result.items);
    setTotal(result.total);
    setPage(nextPage);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      setLoading(true);
      try {
        const [publicResult] = await Promise.all([
          getPublicNewsComments(slug, 1, PAGE_SIZE),
        ]);
        if (active) {
          setComments(publicResult.items);
          setTotal(publicResult.total);
        }
      } catch (reason) {
        if (active) {
          setError(reason instanceof ApiError ? reason.message : "بارگذاری دیدگاه‌ها انجام نشد.");
        }
      }
      try {
        await refreshAccessToken();
        if (active) setSignedIn(true);
      } catch {
        if (active) setSignedIn(false);
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, [slug]);

  const roots = useMemo(
    () => comments.filter((item) => item.parent_id === null),
    [comments],
  );
  const repliesWithoutParent = useMemo(
    () => comments.filter((item) => item.parent_id !== null && !comments.some((parentItem) => parentItem.id === item.parent_id)),
    [comments],
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (!signedIn) {
      setError("برای ثبت دیدگاه ابتدا وارد حساب کاربری شوید.");
      return;
    }
    const clean = content.trim();
    if (clean.length < 3) {
      setError("دیدگاه باید حداقل سه نویسه داشته باشد.");
      return;
    }
    setBusy(true);
    try {
      await createNewsComment(slug, clean, parent?.id ?? null);
      setContent("");
      setParent(null);
      setMessage("دیدگاه شما دریافت شد و پس از بررسی تحریریه نمایش داده می‌شود.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت دیدگاه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  function beginReport(comment: NewsCommentPublicItem) {
    if (!signedIn) {
      setError("برای گزارش دیدگاه ابتدا وارد حساب کاربری شوید.");
      return;
    }
    setReportingCommentId(comment.id);
    setReportReason("other");
    setReportDetails("");
    setError("");
    setMessage("");
  }

  async function submitReport(event: FormEvent<HTMLFormElement>, comment: NewsCommentPublicItem) {
    event.preventDefault();
    if (!signedIn) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await reportNewsComment(comment.id, reportReason, reportDetails.trim() || undefined);
      setReportingCommentId(null);
      setReportDetails("");
      setMessage("گزارش شما ثبت شد. گزارش‌ها توسط ناظر انسانی بررسی می‌شوند.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت گزارش انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  function renderComment(comment: NewsCommentPublicItem, nested = false) {
    return (
      <article className={nested ? "news-comment news-comment-reply" : "news-comment"} key={comment.id}>
        <div className="news-comment-heading">
          <strong>{comment.author_label}</strong>
          <time dateTime={comment.created_at}>{formatDate(comment.created_at)}</time>
        </div>
        <p>{comment.content}</p>
        {comment.edited_at && <small className="news-comment-edited">ویرایش‌شده</small>}
        <div className="news-comment-actions">
          <button type="button" disabled={busy || !signedIn} onClick={() => {
            setParent(comment);
            setMessage("");
            setError("");
          }}>پاسخ</button>
          <button type="button" disabled={busy || !signedIn} onClick={() => beginReport(comment)}>گزارش</button>
        </div>
        {reportingCommentId === comment.id && (
          <form className="news-comment-report-form" onSubmit={(event) => void submitReport(event, comment)}>
            <label>دلیل گزارش
              <select value={reportReason} onChange={(event) => setReportReason(event.target.value as typeof reportReason)}>
                <option value="spam">هرزنامه</option>
                <option value="abuse">توهین و آزار</option>
                <option value="threat">تهدید</option>
                <option value="privacy">نقض حریم خصوصی</option>
                <option value="misinformation">اطلاعات گمراه‌کننده</option>
                <option value="other">سایر</option>
              </select>
            </label>
            <label>شرح تکمیلی (اختیاری)
              <textarea rows={2} maxLength={1000} value={reportDetails} onChange={(event) => setReportDetails(event.target.value)} />
            </label>
            <div className="news-comment-report-actions">
              <button type="submit" disabled={busy || (reportDetails.trim().length > 0 && reportDetails.trim().length < 10)}>
                {busy ? "در حال ارسال..." : "ارسال گزارش"}
              </button>
              <button type="button" disabled={busy} onClick={() => setReportingCommentId(null)}>انصراف</button>
            </div>
          </form>
        )}
        {comments.filter((item) => item.parent_id === comment.id).map((reply) => renderComment(reply, true))}
      </article>
    );
  }

  return (
    <section className="news-comments" aria-labelledby="news-comments-title">
      <div className="news-comments-heading">
        <div>
          <span className="eyebrow">گفت‌وگوی خوانندگان</span>
          <h2 id="news-comments-title">دیدگاه‌ها</h2>
        </div>
        <span className="news-comments-count">{new Intl.NumberFormat("fa-IR").format(total)} دیدگاه</span>
      </div>

      <form className="news-comment-form" onSubmit={submit}>
        {parent && (
          <div className="news-comment-replying">
            <span>در پاسخ به {parent.author_label}</span>
            <button type="button" onClick={() => setParent(null)}>لغو پاسخ</button>
          </div>
        )}
        <label htmlFor={"news-comment-" + slug}>دیدگاه خود را بنویسید</label>
        <textarea
          id={"news-comment-" + slug}
          value={content}
          onChange={(event) => setContent(event.target.value)}
          maxLength={3000}
          minLength={3}
          rows={4}
          placeholder="دیدگاه محترمانه و مرتبط خود را بنویسید..."
          disabled={!signedIn || busy}
        />
        <div className="news-comment-form-footer">
          <small>{signedIn ? "دیدگاه‌ها پیش از نمایش عمومی توسط تحریریه بررسی می‌شوند." : "برای ثبت دیدگاه باید وارد حساب کاربری شوید."}</small>
          {signedIn ? (
            <button type="submit" disabled={busy || content.trim().length < 3}>
              {busy ? "در حال ارسال..." : "ارسال دیدگاه"}
            </button>
          ) : (
            <a href="/login">ورود به حساب</a>
          )}
        </div>
      </form>

      {signedIn && (
        <a className="news-comments-account-link" href="/account/comments">مشاهدهٔ وضعیت و مدیریت دیدگاه‌های من</a>
      )}
      {message && <p className="news-comment-feedback" role="status">{message}</p>}
      {error && <p className="news-comment-error" role="alert">{error}</p>}

      {loading ? (
        <p className="news-comments-empty">در حال بارگذاری دیدگاه‌ها...</p>
      ) : roots.length === 0 && repliesWithoutParent.length === 0 ? (
        <p className="news-comments-empty">هنوز دیدگاهی برای این خبر ثبت نشده است.</p>
      ) : (
        <div className="news-comments-list">
          {roots.map((comment) => renderComment(comment))}
          {repliesWithoutParent.map((comment) => renderComment(comment, true))}
        </div>
      )}

      {comments.length < total && (
        <button
          type="button"
          className="news-comments-more"
          disabled={busy || loading}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              await loadComments(page + 1, true);
            } catch (reason) {
              setError(reason instanceof ApiError ? reason.message : "بارگذاری دیدگاه‌های بیشتر انجام نشد.");
            } finally {
              setBusy(false);
            }
          }}
        >
          دیدگاه‌های بیشتر
        </button>
      )}
    </section>
  );
}
