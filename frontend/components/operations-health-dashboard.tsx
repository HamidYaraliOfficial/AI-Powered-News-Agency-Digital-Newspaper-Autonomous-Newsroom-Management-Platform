"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  NotificationDigestOperationsResponse,
  WorkerHeartbeatResponse,
  getMyRoles,
  getNotificationDigestOperations,
  reviewNotificationDigestDelivery,
  type NotificationDigestManualReviewResolution,
  getWorkerHeartbeats,
  refreshAccessToken,
} from "@/lib/api";

const WORKER_LABELS: Record<string, string> = {
  "ai-worker": "پردازش وظایف هوش مصنوعی",
  "news-publisher": "انتشار و زمان‌بندی خبر",
  "notification-digest-worker": "خلاصهٔ روزانهٔ اعلان‌ها",
};

const STATUS_LABELS: Record<string, string> = {
  starting: "در حال شروع",
  idle: "آماده",
  busy: "در حال کار",
  error: "دارای خطا",
  stale: "heartbeat قدیمی",
  unknown: "نامشخص",
  unavailable: "غیرقابل دسترس",
};

function number(value: number) {
  return value.toLocaleString("fa-IR");
}

function timestamp(value: string | null) {
  return value ? new Date(value).toLocaleString("fa-IR") : "ثبت نشده";
}

export function OperationsHealthDashboard() {
  const [workers, setWorkers] = useState<WorkerHeartbeatResponse | null>(null);
  const [digests, setDigests] = useState<NotificationDigestOperationsResponse | null>(null);
  const [authorized, setAuthorized] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [reviewFeedback, setReviewFeedback] = useState<Record<string, string>>({});
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [reviewSummary, setReviewSummary] = useState("");

  const digestStatusCards = useMemo(() => {
    if (!digests) return [];
    return [
      ["در صف", digests.status_counts.pending],
      ["در حال ارسال", digests.status_counts.sending],
      ["ارسال موفق", digests.status_counts.sent],
      ["نیازمند retry امن", digests.status_counts.failed],
      ["نتیجهٔ نامشخص", digests.status_counts.delivery_unknown],
      ["لغوشده", digests.status_counts.cancelled],
    ] as const;
  }, [digests]);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      try {
        await refreshAccessToken();
        const roles = await getMyRoles();
        if (!roles.includes("super_admin")) {
          if (active) setError("این صفحه فقط برای مدیرکل مجاز است.");
          return;
        }
        const [workerStatus, digestStatus] = await Promise.all([
          getWorkerHeartbeats(),
          getNotificationDigestOperations(),
        ]);
        if (active) {
          setWorkers(workerStatus);
          setDigests(digestStatus);
          setAuthorized(true);
        }
      } catch (reason) {
        if (active) {
          setError(
            reason instanceof ApiError
              ? reason.status === 403
                ? "دسترسی مدیرکل لازم است."
                : reason.message
              : "دریافت وضعیت workerها و digest انجام نشد.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    }
    void load();
    return () => { active = false; };
  }, [refreshKey]);

  function refresh() {
    setRefreshing(true);
    setRefreshKey((current) => current + 1);
  }

  async function submitDigestReview(
    deliveryId: string,
    resolution: NotificationDigestManualReviewResolution,
  ) {
    const reason = (reviewNotes[deliveryId] ?? "").trim();
    if (reason.length < 20) {
      setReviewFeedback((current) => ({
        ...current,
        [deliveryId]: "دلیل بازبینی باید حداقل ۲۰ نویسه داشته باشد.",
      }));
      return;
    }

    setReviewingId(deliveryId);
    setReviewFeedback((current) => ({ ...current, [deliveryId]: "" }));
    try {
      const result = await reviewNotificationDigestDelivery(
        deliveryId,
        resolution,
        reason,
      );
      setReviewFeedback((current) => ({
        ...current,
        [deliveryId]:
          result.status === "sent"
            ? "تحویل با بررسی انسانی به‌عنوان ارسال‌شده ثبت شد."
            : "ارسال‌نشدن تأیید شد؛ retry محدود در صف قرار گرفت.",
      }));
      setReviewNotes((current) => ({ ...current, [deliveryId]: "" }));
      setReviewSummary(
        result.status === "sent"
          ? "تحویل با بررسی انسانی به‌عنوان ارسال‌شده نهایی شد."
          : "عدم ارسال تأیید شد و یک تلاش محدود در صف worker قرار گرفت.",
      );
      setRefreshing(true);
      setRefreshKey((current) => current + 1);
    } catch (reason) {
      setReviewFeedback((current) => ({
        ...current,
        [deliveryId]:
          reason instanceof ApiError
            ? reason.message
            : "ثبت تصمیم بازبینی انجام نشد.",
      }));
    } finally {
      setReviewingId(null);
    }
  }

  return (
    <main className="site-shell operations-health-dashboard">
      <header className="browser-header performance-header">
        <div>
          <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
          <span className="eyebrow">Operational health · Super administrator</span>
          <h1>پایش workerها و تحویل اعلان‌ها</h1>
          <p>وضعیت heartbeat سرویس‌ها و تحویل روزانهٔ اعلان‌ها؛ بدون نمایش ایمیل، شناسهٔ کاربر یا محتوای خصوصی اعلان‌ها.</p>
        </div>
        <button
          type="button"
          className="newsroom-primary-button"
          onClick={refresh}
          disabled={loading || refreshing}
        >
          {refreshing ? "در حال به‌روزرسانی..." : "به‌روزرسانی"}
        </button>
      </header>

      {loading && <p className="news-empty">در حال بارگذاری وضعیت عملیات...</p>}
      {error && <p className="news-error" role="alert">{error}</p>}

      {!loading && !authorized && (
        <section className="newsroom-empty">
          <h2>دسترسی مدیرکل لازم است</h2>
          <p>{error || "این گزارش فقط برای super_admin مجاز است."}</p>
        </section>
      )}

      {authorized && workers && digests && (
        <>
          <section className="newsroom-panel">
            <div className="newsroom-panel-heading">
              <div>
                <span className="eyebrow">Worker heartbeats</span>
                <h2>سلامت سرویس‌های پس‌زمینه</h2>
              </div>
              <span className={"operations-redis-state " + (workers.redis_available ? "available" : "unavailable")}>
                Redis: {workers.redis_available ? "در دسترس" : "غیرقابل دسترس"}
              </span>
            </div>
            <div className="operations-worker-grid">
              {workers.workers.map((worker) => (
                <article className="operations-worker-card" key={worker.worker}>
                  <div>
                    <strong>{WORKER_LABELS[worker.worker] ?? worker.worker}</strong>
                    <span className={"operations-state state-" + worker.status}>
                      {STATUS_LABELS[worker.status] ?? worker.status}
                    </span>
                  </div>
                  <small>آخرین heartbeat: {timestamp(worker.last_seen_at)}</small>
                  <small>
                    {worker.age_seconds === null
                      ? "سن heartbeat ثبت نشده"
                      : number(worker.age_seconds) + " ثانیه قبل"}
                  </small>
                </article>
              ))}
            </div>
            <p className="operations-footnote">
              زمان بررسی: {timestamp(workers.checked_at)}. وضعیت stale یا unavailable به معنی توقف قطعی worker نیست؛ ابتدا Redis و آخرین لاگ سرویس را بررسی کنید.
            </p>
          </section>

          <section className="newsroom-panel">
            <div className="newsroom-panel-heading">
              <div>
                <span className="eyebrow">Daily email digest</span>
                <h2>وضعیت تحویل digest</h2>
              </div>
              <span className="operations-digest-total">
                {number(digests.delivery_unknown.length)} مورد در فهرست بررسی
              </span>
            </div>
            <div className="operations-digest-grid">
              {digestStatusCards.map(([label, value]) => (
                <article className="operations-digest-card" key={label}>
                  <span>{label}</span>
                  <strong>{number(value)}</strong>
                </article>
              ))}
            </div>

            <div className="operations-unknown-heading">
              <h3>تحویل‌های با نتیجهٔ نامشخص</h3>
              <p>این موارد خودکار resend نمی‌شوند؛ پیش از هر اقدام، گزارش SMTP و mail provider را بررسی کنید.</p>
            </div>
            {reviewSummary && (
              <p className="operations-review-summary" role="status">{reviewSummary}</p>
            )}
            {digests.delivery_unknown.length === 0 ? (
              <p className="performance-empty">تحویل نامشخصی ثبت نشده است.</p>
            ) : (
              <div className="operations-unknown-list">
                {digests.delivery_unknown.map((item) => (
                  <article className="operations-unknown-row" key={item.id}>
                    <div>
                      <strong>{item.period_key}</strong>
                      <small>شناسهٔ تحویل: <code>{item.id}</code></small>
                      <small>ایجاد: {timestamp(item.created_at)}</small>
                    </div>
                    <div>
                      <span>{number(item.notification_count)} اعلان · {number(item.attempt_count)} تلاش</span>
                      <small>کد خطا: {item.last_error_code ?? "ثبت نشده"}</small>
                    </div>
                    <div className="operations-review-controls">
                      <label htmlFor={"digest-review-" + item.id}>
                        مستندات بررسی SMTP و دلیل تصمیم را ثبت کنید
                      </label>
                      <textarea
                        id={"digest-review-" + item.id}
                        value={reviewNotes[item.id] ?? ""}
                        onChange={(event) => setReviewNotes((current) => ({
                          ...current,
                          [item.id]: event.target.value,
                        }))}
                        minLength={20}
                        maxLength={1200}
                        rows={3}
                        placeholder="برای مثال: در پنل ارائه‌دهنده با Message-ID جست‌وجو شد و پذیرش/عدم پذیرش پیام تأیید شد..."
                        disabled={reviewingId === item.id}
                      />
                      <div className="operations-review-actions">
                        <button
                          type="button"
                          className="operations-review-confirm-sent"
                          disabled={reviewingId !== null || (reviewNotes[item.id] ?? "").trim().length < 20}
                          onClick={() => void submitDigestReview(item.id, "confirmed_sent")}
                        >
                          {reviewingId === item.id ? "در حال ثبت..." : "ارسال قبلی تأیید شد"}
                        </button>
                        <button
                          type="button"
                          className="operations-review-confirm-not-sent"
                          disabled={reviewingId !== null || (reviewNotes[item.id] ?? "").trim().length < 20 || item.attempt_count >= 5}
                          onClick={() => void submitDigestReview(item.id, "confirmed_not_sent")}
                        >
                          ارسال‌نشدن قطعی است؛ retry محدود
                        </button>
                      </div>
                      {item.attempt_count >= 5 && (
                        <small className="operations-review-warning">
                          سقف تلاش‌ها تکمیل شده است؛ retry از این صفحه مجاز نیست.
                        </small>
                      )}
                      {reviewFeedback[item.id] && (
                        <p className="operations-review-feedback" role="status">
                          {reviewFeedback[item.id]}
                        </p>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
            <p className="operations-footnote">
              بازبینی فقط با استناد به گزارش ارائه‌دهندهٔ ایمیل انجام شود. «ارسال قبلی تأیید شد» تحویل را نهایی می‌کند؛ «ارسال‌نشدن قطعی است» تنها در صورت اثبات عدم پذیرش پیام توسط SMTP، یک retry محدود و حسابرسی‌شده را فعال می‌کند. هیچ retry کورکورانه‌ای مجاز نیست.
            </p>
            <a className="account-security-link operations-runbook-link" href="https://github.com/HamidYaraliOfficial/AI-Powered-News-Agency-Digital-Newspaper-Autonomous-Newsroom-Management-Platform/blob/main/docs/NOTIFICATION_DIGEST.md">
              راهنمای چرخهٔ تحویل digest
            </a>
          </section>
        </>
      )}
    </main>
  );
}
