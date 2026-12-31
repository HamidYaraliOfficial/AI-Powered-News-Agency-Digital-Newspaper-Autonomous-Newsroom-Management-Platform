"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AIAgentTaskDto,
  ApiError,
  getAIAgentReviewInbox,
  refreshAccessToken,
  reviewAIAgentTask,
} from "@/lib/api";

const REVIEW_LABELS: Record<NonNullable<AIAgentTaskDto["review_status"]>, string> = {
  pending: "در انتظار بررسی مستقل",
  approved: "تأیید بازبین",
  revision_requested: "نیازمند بازنگری",
  rejected: "ردشده",
};

function formatDate(value: string) {
  return new Date(value).toLocaleString("fa-IR");
}

export function AIAgentReviewInbox() {
  const [items, setItems] = useState<AIAgentTaskDto[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [decision, setDecision] = useState<"approved" | "revision_requested" | "rejected">("approved");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const selected = useMemo(
    () => items.find((item) => item.id === selectedId) ?? null,
    [items, selectedId],
  );

  async function load() {
    await refreshAccessToken();
    const rows = await getAIAgentReviewInbox();
    setItems(rows);
    setSelectedId((current) => current && rows.some((item) => item.id === current)
      ? current
      : rows[0]?.id ?? null);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await load();
      } catch (reason) {
        if (active) setError(reason instanceof ApiError
          ? reason.message
          : "دریافت صندوق بازبینی انجام نشد.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, []);

  async function submitReview() {
    if (!selected) return;
    if (note.trim().length < 10) {
      setError("برای ثبت تصمیم، یادداشت مستند حداقل ۱۰ نویسه‌ای لازم است.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await reviewAIAgentTask(selected.id, { decision, note: note.trim() });
      setNote("");
      setMessage("تصمیم بازبینی ثبت شد و به digest خروجی همین task متصل گردید.");
      await load();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت تصمیم بازبینی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <span className="eyebrow">AI governance · Human-in-the-loop</span>
        <h1>صندوق بازبینی مستقل خروجی‌های AI</h1>
        <p>خروجی‌های تولیدشده تا زمان تصمیم مستقل انسانی صرفاً پیشنهاد هستند. سازندهٔ task نمی‌تواند خروجی خود را تأیید کند و تصمیم ثبت‌شده به SHA-256 همان خروجی متصل و غیرقابل بازنویسی است.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {message && <p className="newsroom-feedback" role="status">{message}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Pending approvals</span><h2>خروجی‌های در انتظار بررسی</h2></div>
          <button type="button" disabled={busy || loading} onClick={() => void load()}>تازه‌سازی</button>
        </div>
        {loading ? (
          <p className="news-empty">در حال بارگذاری صندوق...</p>
        ) : items.length === 0 ? (
          <p className="news-empty">خروجی تکمیل‌شدهٔ در انتظار بررسی وجود ندارد.</p>
        ) : (
          <div className="ai-review-list">
            {items.map((item) => (
              <button
                type="button"
                key={item.id}
                className={"ai-review-item" + (item.id === selectedId ? " selected" : "")}
                onClick={() => { setSelectedId(item.id); setNote(""); setError(""); }}
              >
                <span>
                  <strong>{item.agent_slug}</strong>
                  <small>{item.task_type} · {item.id.slice(0, 8)}</small>
                </span>
                <span className="ai-review-pending">در انتظار بررسی</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {selected && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Task output · {selected.agent_slug}</span><h2>خروجی نیازمند داوری</h2></div>
            <span className="ai-review-pending">{REVIEW_LABELS[selected.review_status ?? "pending"]}</span>
          </div>
          <div className="ai-review-meta">
            <span>نوع task: {selected.task_type}</span>
            <span>ثبت: {formatDate(selected.created_at)}</span>
            <span>تکمیل: {selected.completed_at ? formatDate(selected.completed_at) : "—"}</span>
            <span>تلاش: {selected.attempts}</span>
          </div>
          <div className="ai-review-source">
            <h3>متن ورودی (منبع غیرقابل اعتماد)</h3>
            <p>{selected.input_text}</p>
          </div>
          <div className="ai-review-output">
            <h3>خروجی تولیدشده</h3>
            <p>{selected.output_text}</p>
            {selected.output_digest && <small dir="ltr">SHA-256: {selected.output_digest}</small>}
          </div>
          <div className="ai-review-decision">
            <label>تصمیم بازبین
              <select value={decision} onChange={(event) => setDecision(event.target.value as typeof decision)}>
                <option value="approved">تأیید برای استفاده به‌عنوان draft تحریریه</option>
                <option value="revision_requested">درخواست بازنگری / اجرای مجدد</option>
                <option value="rejected">رد خروجی</option>
              </select>
            </label>
            <label>یادداشت مستند بازبینی
              <textarea rows={4} maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)}
                placeholder="منبع و شواهد، خطاهای factual، ابهام‌ها، مخاطرات حقوقی و دلیل تصمیم را ثبت کنید." />
            </label>
            <p className="tip-privacy-note">تأیید فقط به معنی مجاز بودن استفاده از خروجی برای تهیهٔ draft است؛ خبر همچنان باید در مسیر عادی منبع، راستی‌آزمایی، حقوق رسانه و تأیید سردبیری بررسی شود. این تصمیم خبر را منتشر نمی‌کند.</p>
            <button type="button" className="newsroom-primary-button" disabled={busy || note.trim().length < 10}
              onClick={() => void submitReview()}>
              {busy ? "در حال ثبت..." : "ثبت تصمیم غیرقابل بازنویسی"}
            </button>
          </div>
        </section>
      )}
    </main>
  );
}
