"use client";

import { FormEvent, useState } from "react";
import {
  ApiError,
  ReaderFeedbackCreated,
  ReaderFeedbackPublic,
  ReaderFeedbackStatus,
  ReaderFeedbackType,
  submitReaderFeedback,
  trackReaderFeedback,
} from "@/lib/api";

const STATUS_LABELS: Record<ReaderFeedbackStatus, string> = {
  received: "ثبت‌شده",
  triaged: "دسته‌بندی اولیه",
  in_review: "در حال بررسی",
  resolved: "مختومه با نتیجه",
  rejected: "پذیرفته‌نشده",
};

function formatDate(value: string) {
  return new Date(value).toLocaleString("fa-IR");
}

export function ReaderFeedbackPortal() {
  const [mode, setMode] = useState<"submit" | "track">("submit");
  const [feedbackType, setFeedbackType] = useState<ReaderFeedbackType>("correction");
  const [articleSlug, setArticleSlug] = useState("");
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [contactConsent, setContactConsent] = useState(false);
  const [trackingCode, setTrackingCode] = useState("");
  const [created, setCreated] = useState<ReaderFeedbackCreated | null>(null);
  const [tracked, setTracked] = useState<ReaderFeedbackPublic | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    setCreated(null);
    try {
      const result = await submitReaderFeedback({
        feedback_type: feedbackType,
        article_slug: articleSlug.trim() || null,
        title: title.trim(),
        message: message.trim(),
        contact_email: email.trim() || null,
        contact_consent: contactConsent,
      });
      setCreated(result);
      setTitle("");
      setMessage("");
      setEmail("");
      setContactConsent(false);
      setNotice(result.message);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت درخواست انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function track(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    setTracked(null);
    try {
      const result = await trackReaderFeedback(trackingCode.trim());
      setTracked(result);
    } catch (reason) {
      setError(reason instanceof ApiError && reason.status === 404
        ? "کد رهگیری معتبر نیست یا پیدا نشد."
        : reason instanceof ApiError ? reason.message : "پیگیری درخواست انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell reader-feedback-shell">
      <header className="browser-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Reader services · Corrections & complaints</span>
        <h1>ارتباط با تحریریه</h1>
        <p>برای گزارش خطا، درخواست اصلاح خبر یا ثبت شکایت از فرایند انتشار از این سامانه استفاده کنید. هر درخواست کد رهگیری مستقل دارد.</p>
      </header>

      <div className="reader-feedback-tabs" role="group" aria-label="نوع عملیات">
        <button type="button" aria-pressed={mode === "submit"} onClick={() => { setMode("submit"); setError(""); setTracked(null); }}>ثبت درخواست جدید</button>
        <button id="track" type="button" aria-pressed={mode === "track"} onClick={() => { setMode("track"); setError(""); setCreated(null); }}>پیگیری با کد رهگیری</button>
      </div>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      {mode === "submit" ? (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Secure intake</span><h2>فرم ثبت درخواست</h2></div>
          </div>
          <form className="reader-feedback-form" onSubmit={submit}>
            <label>نوع درخواست
              <select value={feedbackType} onChange={(event) => setFeedbackType(event.target.value as ReaderFeedbackType)}>
                <option value="correction">درخواست اصلاح خبر</option>
                <option value="complaint">شکایت یا گزارش مشکل</option>
              </select>
            </label>
            <label>پیوند خبر (اختیاری)
              <input dir="ltr" maxLength={160} value={articleSlug} onChange={(event) => setArticleSlug(event.target.value)} placeholder="published-story-slug" />
            </label>
            <label>عنوان درخواست
              <input required minLength={5} maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label>شرح درخواست
              <textarea required minLength={30} maxLength={10000} value={message} onChange={(event) => setMessage(event.target.value)} />
            </label>
            <label>ایمیل برای تماس (اختیاری)
              <input type="email" autoComplete="email" maxLength={320} dir="ltr" value={email} onChange={(event) => setEmail(event.target.value)} />
            </label>
            <label className="reader-feedback-consent">
              <input type="checkbox" checked={contactConsent} onChange={(event) => setContactConsent(event.target.checked)} />
              <span>در صورت درج ایمیل، رضایت می‌دهم تحریریه برای پیگیری این درخواست با من تماس بگیرد.</span>
            </label>
            <p className="tip-privacy-note">عنوان و شرح درخواست و ایمیل تماس با کلید مستقل رمزگذاری می‌شوند. کد رهگیری فقط هنگام ثبت نمایش داده می‌شود؛ آن را ذخیره کنید و در اختیار دیگران قرار ندهید.</p>
            <button type="submit" className="newsroom-primary-button" disabled={busy || (email.trim().length > 0 && !contactConsent)}>
              {busy ? "در حال ثبت..." : "ثبت و دریافت کد رهگیری"}
            </button>
          </form>
          {created && (
            <div className="reader-feedback-admin-panel">
              <strong>درخواست ثبت شد. کد رهگیری را ذخیره کنید:</strong>
              <code className="reader-feedback-tracking-code">{created.tracking_code}</code>
              <span className="reader-feedback-admin-meta">وضعیت: {STATUS_LABELS[created.status]} · {formatDate(created.received_at)}</span>
              <button type="button" className="session-revoke-button" onClick={() => { setTrackingCode(created.tracking_code); setMode("track"); setCreated(null); }}>
                پیگیری همین درخواست
              </button>
            </div>
          )}
        </section>
      ) : (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading"><div><span className="eyebrow">Private tracking</span><h2>پیگیری درخواست</h2></div></div>
          <form className="reader-feedback-form" onSubmit={track}>
            <label>کد رهگیری
              <input required minLength={36} maxLength={128} dir="ltr" autoComplete="off" spellCheck={false} value={trackingCode} onChange={(event) => setTrackingCode(event.target.value)} placeholder="DF-..." />
            </label>
            <p className="tip-privacy-note">برای پیگیری، کد کامل لازم است. وضعیت و پیام‌های عمومی نمایش داده می‌شوند؛ متن محرمانهٔ درخواست، ایمیل و یادداشت داخلی در این صفحه منتشر نمی‌شود.</p>
            <button type="submit" className="newsroom-primary-button" disabled={busy || trackingCode.trim().length < 36}>{busy ? "در حال بررسی..." : "نمایش وضعیت"}</button>
          </form>
          {tracked && (
            <div className="reader-feedback-admin-panel">
              <div className="reader-feedback-admin-meta">
                <strong>{tracked.feedback_type === "correction" ? "درخواست اصلاح خبر" : "شکایت خواننده"}</strong>
                <span>وضعیت: {STATUS_LABELS[tracked.status]}</span>
                <span>ثبت: {formatDate(tracked.received_at)}</span>
                {tracked.article_slug && <a href={"/news/" + encodeURIComponent(tracked.article_slug)}>مشاهدهٔ خبر مرتبط</a>}
              </div>
              {tracked.public_resolution && <p className="reader-feedback-admin-private">{tracked.public_resolution}</p>}
              <div className="reader-feedback-history">
                {tracked.history.map((item, index) => (
                  <article className="reader-feedback-history-item" key={item.created_at + "-" + index}>
                    <strong>{STATUS_LABELS[item.status]}</strong>
                    <p>{item.message}</p>
                    <time dateTime={item.created_at}>{formatDate(item.created_at)}</time>
                  </article>
                ))}
              </div>
              <small>آخرین به‌روزرسانی: {formatDate(tracked.updated_at)}</small>
            </div>
          )}
        </section>
      )}

      <footer className="site-footer">
        <a className="footer-brand" href="/">دیدبان.</a>
        <p>درخواست‌های ثبت‌شده در مسیر مستقل تحریریه پیگیری می‌شوند.</p>
      </footer>
    </main>
  );
}
