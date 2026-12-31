"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  ReaderFeedbackAdminItem,
  ReaderFeedbackStaffCandidate,
  ReaderFeedbackStatus,
  getReaderFeedback,
  getReaderFeedbackStaff,
  refreshAccessToken,
  updateReaderFeedback,
} from "@/lib/api";

const STATUS_OPTIONS: { value: ReaderFeedbackStatus; label: string }[] = [
  { value: "received", label: "ثبت‌شده" },
  { value: "triaged", label: "دسته‌بندی اولیه" },
  { value: "in_review", label: "در حال بررسی" },
  { value: "resolved", label: "مختومه با نتیجه" },
  { value: "rejected", label: "پذیرفته‌نشده" },
];

function formatDate(value: string) {
  return new Date(value).toLocaleString("fa-IR");
}

export function ReaderFeedbackManager() {
  const [items, setItems] = useState<ReaderFeedbackAdminItem[]>([]);
  const [staff, setStaff] = useState<ReaderFeedbackStaffCandidate[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<ReaderFeedbackStatus | "all">("all");
  const [status, setStatus] = useState<ReaderFeedbackStatus>("received");
  const [assigneeId, setAssigneeId] = useState("");
  const [publicMessage, setPublicMessage] = useState("");
  const [internalNote, setInternalNote] = useState("");
  const [publicResolution, setPublicResolution] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selected = useMemo(
    () => items.find((item) => item.id === selectedId) ?? null,
    [items, selectedId],
  );

  async function load() {
    await refreshAccessToken();
    const [result, candidates] = await Promise.all([
      getReaderFeedback(statusFilter === "all" ? undefined : statusFilter, undefined, 100),
      getReaderFeedbackStaff(),
    ]);
    setItems(result.items);
    setStaff(candidates);
    setSelectedId((current) => current && result.items.some((item) => item.id === current)
      ? current
      : result.items[0]?.id ?? null);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await load();
      } catch (reason) {
        if (active) setError(
          reason instanceof ApiError && reason.status === 401
            ? "برای ورود به صندوق، ابتدا وارد حساب تحریریه شوید."
            : reason instanceof ApiError
              ? reason.message
              : "دریافت پرونده‌ها انجام نشد.",
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, [statusFilter]);

  useEffect(() => {
    if (!selected) return;
    setStatus(selected.status);
    setAssigneeId(selected.assigned_to_user_id ?? "");
    setPublicMessage("");
    setInternalNote("");
    setPublicResolution(selected.public_resolution ?? "");
  }, [selectedId]);

  async function save() {
    if (!selected) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await updateReaderFeedback(selected.id, {
        status,
        assigned_to_user_id: assigneeId || null,
        public_message: publicMessage.trim() || null,
        internal_note: internalNote.trim() || null,
        ...(status === "resolved" ? { public_resolution: publicResolution.trim() || null } : {}),
      });
      setPublicMessage("");
      setInternalNote("");
      await load();
      setNotice("پرونده به‌روزرسانی شد و تغییرات در تاریخچه ثبت شدند.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ذخیرهٔ تغییرات انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <span className="eyebrow">Reader relations · Private case management</span>
        <h1>صندوق اصلاحیه و شکایت خوانندگان</h1>
        <p>شرح و اطلاعات تماس در این میز فقط برای نقش‌های دارای مجوز مدیریت بازخورد قابل مشاهده‌اند. پیام‌های عمومی از یادداشت‌های داخلی جدا نگهداری می‌شوند.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Case inbox</span><h2>پرونده‌ها</h2></div>
          <label>
            وضعیت
            <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as ReaderFeedbackStatus | "all")}>
              <option value="all">همه</option>
              {STATUS_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </select>
          </label>
        </div>
        {loading ? (
          <p className="news-empty">در حال دریافت پرونده‌ها...</p>
        ) : items.length === 0 ? (
          <p className="news-empty">پرونده‌ای برای این فیلتر وجود ندارد.</p>
        ) : (
          <div className="reader-feedback-admin-list">
            {items.map((item) => (
              <button
                type="button"
                key={item.id}
                className={"reader-feedback-admin-row" + (item.id === selectedId ? " selected" : "")}
                onClick={() => setSelectedId(item.id)}
              >
                <div>
                  <span className="eyebrow">{item.feedback_type === "correction" ? "درخواست اصلاح خبر" : "شکایت خواننده"} · {STATUS_OPTIONS.find((option) => option.value === item.status)?.label}</span>
                  <h3>{item.title}</h3>
                  <p>{item.article_slug ? "خبر: " + item.article_slug + " · " : ""}{item.assigned_to_email ? "مسئول: " + item.assigned_to_email : "بدون مسئول"}</p>
                </div>
                <small>{formatDate(item.created_at)}</small>
              </button>
            ))}
          </div>
        )}
      </section>

      {selected && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Private case details</span><h2>{selected.title}</h2></div>
            <span className="newsroom-note">{selected.feedback_type === "correction" ? "اصلاحیه" : "شکایت"}</span>
          </div>
          <div className="reader-feedback-admin-meta">
            <span>ثبت: {formatDate(selected.created_at)}</span>
            <span>به‌روزرسانی: {formatDate(selected.updated_at)}</span>
            {selected.article_slug && <a href={"/news/" + encodeURIComponent(selected.article_slug)}>خبر مرتبط</a>}
            {selected.contact_email && <a href={"mailto:" + selected.contact_email}>{selected.contact_email}</a>}
          </div>
          <div className="reader-feedback-admin-private">{selected.message}</div>

          <div className="reader-feedback-admin-panel">
            <div className="newsroom-form-grid">
              <label>وضعیت پرونده
                <select value={status} onChange={(event) => setStatus(event.target.value as ReaderFeedbackStatus)}>
                  {STATUS_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                </select>
              </label>
              <label>مسئول پرونده
                <select value={assigneeId} onChange={(event) => setAssigneeId(event.target.value)}>
                  <option value="">بدون مسئول</option>
                  {staff.map((candidate) => (
                    <option key={candidate.id} value={candidate.id}>{candidate.email}</option>
                  ))}
                </select>
              </label>
            </div>
            <label>پیام قابل مشاهده برای خواننده
              <textarea rows={3} maxLength={1200} value={publicMessage} onChange={(event) => setPublicMessage(event.target.value)} />
            </label>
            <label>یادداشت داخلی محرمانه
              <textarea rows={3} maxLength={5000} value={internalNote} onChange={(event) => setInternalNote(event.target.value)} />
            </label>
            {status === "resolved" && (
              <label>نتیجهٔ نهایی قابل مشاهده برای خواننده
                <textarea rows={3} required maxLength={3000} value={publicResolution} onChange={(event) => setPublicResolution(event.target.value)} />
              </label>
            )}
            <button type="button" className="newsroom-primary-button" disabled={busy} onClick={() => void save()}>
              {busy ? "در حال ذخیره..." : "ذخیره و ثبت در تاریخچه"}
            </button>
          </div>

          <div className="reader-feedback-history">
            <h3>تاریخچهٔ پرونده</h3>
            {selected.history.map((event) => (
              <article className="reader-feedback-history-item" key={event.id}>
                <strong>{event.event_type === "received" ? "ثبت درخواست" : event.event_type === "assigned" ? "ارجاع" : event.event_type === "status_changed" ? "تغییر وضعیت" : "به‌روزرسانی"}</strong>
                <div className="reader-feedback-admin-meta">
                  {event.from_status && <span>از: {STATUS_OPTIONS.find((option) => option.value === event.from_status)?.label}</span>}
                  {event.to_status && <span>به: {STATUS_OPTIONS.find((option) => option.value === event.to_status)?.label}</span>}
                  <time dateTime={event.created_at}>{formatDate(event.created_at)}</time>
                </div>
                {event.public_message && <p>{event.public_message}</p>}
                {event.internal_note && <div className="reader-feedback-admin-private"><strong>یادداشت داخلی:</strong> {event.internal_note}</div>}
              </article>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
