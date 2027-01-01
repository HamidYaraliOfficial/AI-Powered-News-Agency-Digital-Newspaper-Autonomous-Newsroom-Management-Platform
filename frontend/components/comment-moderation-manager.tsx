"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  NewsCommentAdmin,
  NewsCommentAppeal,
  NewsCommentReportAdmin,
  NewsCommentUserBlockDto,
  getManagedNewsComment,
  getManagedNewsComments,
  getNewsCommentAppeals,
  getNewsCommentReports,
  getNewsCommentUserBlocks,
  blockUserFromCommenting,
  createAIAgentTask,
  liftNewsCommentUserBlock,
  moderateNewsComment,
  refreshAccessToken,
  reviewNewsCommentAppeal,
} from "@/lib/api";

type QueueStatus = "pending" | "reported" | "approved" | "rejected" | "hidden" | "spam";
type Decision = "approved" | "rejected" | "hidden" | "spam";

const STATUS_LABELS: Record<QueueStatus, string> = {
  pending: "در انتظار تأیید",
  reported: "گزارش‌شده",
  approved: "تأییدشده",
  rejected: "ردشده",
  hidden: "پنهان‌شده",
  spam: "هرزنامه",
};

const REASON_LABELS: Record<NewsCommentReportAdmin["reason"], string> = {
  spam: "هرزنامه",
  abuse: "توهین و آزار",
  threat: "تهدید",
  privacy: "نقض حریم خصوصی",
  misinformation: "اطلاعات گمراه‌کننده",
  other: "سایر",
};

function formatDate(value: string) {
  return new Date(value).toLocaleString("fa-IR");
}

export function CommentModerationManager() {
  const [queueStatus, setQueueStatus] = useState<QueueStatus>("pending");
  const [comments, setComments] = useState<NewsCommentAdmin[]>([]);
  const [reports, setReports] = useState<NewsCommentReportAdmin[]>([]);
  const [appeals, setAppeals] = useState<NewsCommentAppeal[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<NewsCommentAdmin | null>(null);
  const [userBlocks, setUserBlocks] = useState<NewsCommentUserBlockDto[]>([]);
  const [blockReason, setBlockReason] = useState("");
  const [blockExpiry, setBlockExpiry] = useState("");
  const [liftReason, setLiftReason] = useState("");
  const [decision, setDecision] = useState<Decision>("approved");
  const [reason, setReason] = useState("");
  const [appealNote, setAppealNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [aiTaskId, setAiTaskId] = useState<string | null>(null);

  const selected = useMemo(
    () => selectedDetail ?? comments.find((item) => item.id === selectedId) ?? null,
    [comments, selectedId, selectedDetail],
  );

  useEffect(() => {
    let active = true;
    if (!selected?.author_user_id) {
      setUserBlocks([]);
      return () => { active = false; };
    }
    getNewsCommentUserBlocks(selected.author_user_id)
      .then((result) => {
        if (active) setUserBlocks(result.items);
      })
      .catch((reason) => {
        if (active) setError(reason instanceof ApiError ? reason.message : "دریافت تاریخچهٔ تعلیق‌ها انجام نشد.");
      });
    return () => { active = false; };
  }, [selected?.author_user_id]);

  async function load() {
    await refreshAccessToken();
    const [queue, openReports, pendingAppeals] = await Promise.all([
      getManagedNewsComments(queueStatus, 1, 100),
      getNewsCommentReports("open", 1, 100),
      getNewsCommentAppeals("pending", 100),
    ]);
    setComments(queue.items);
    setReports(openReports.items);
    setAppeals(pendingAppeals);
    setSelectedId((current) => current && queue.items.some((item) => item.id === current)
      ? current
      : queue.items[0]?.id ?? null);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await load();
      } catch (reason) {
        if (active) {
          setError(reason instanceof ApiError
            ? reason.message
            : "دریافت صف نظارت بر دیدگاه‌ها انجام نشد.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, [queueStatus]);

  async function refresh() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await load();
      setNotice("صف نظرات، گزارش‌ها و اعتراض‌ها تازه‌سازی شد.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "تازه‌سازی صف انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function requestAiTriage() {
    if (!selected) return;
    setBusy(true);
    setError("");
    setNotice("");
    setAiTaskId(null);
    try {
      const queued = await createAIAgentTask({
        agent_slug: "comment-moderator",
        task_type: "comment_moderation",
        content: JSON.stringify({
          comment_id: selected.id,
          article_slug: selected.article_slug,
          article_title: selected.article_title,
          comment_text: selected.content,
          current_status: selected.status,
          open_report_count: selected.report_count,
          prior_moderation_reason: selected.moderation_reason,
        }),
        instruction: "Classify possible policy concerns and recommend a human review path. Return JSON only. Do not decide or execute moderation.",
      });
      setAiTaskId(queued.id);
      setNotice("پیشنهاد AI در صف قرار گرفت. خروجی فقط برای کمک به ناظر است و هیچ وضعیت دیدگاهی را تغییر نمی‌دهد.");
    } catch (reason) {
      setError(reason instanceof ApiError
        ? reason.message
        : "ایجاد وظیفهٔ پیشنهاد نظارت AI انجام نشد. وضعیت Gateway و مجوز مدل را بررسی کنید.");
    } finally {
      setBusy(false);
    }
  }

  async function applyModeration() {
    if (!selected) return;
    if (decision !== "approved" && reason.trim().length < 10) {
      setError("برای رد، پنهان‌سازی یا علامت‌گذاری هرزنامه، دلیل مستند حداقل ۱۰ نویسه‌ای لازم است.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await moderateNewsComment(selected.id, decision, reason.trim() || undefined);
      setReason("");
      setNotice("تصمیم نظارتی ذخیره شد؛ گزارش‌های باز مرتبط نیز با همین تصمیم رسیدگی شدند.");
      await load();
      setSelectedDetail(null);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت تصمیم نظارتی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function suspendSelectedAuthor() {
    if (!selected?.author_user_id) return;
    if (blockReason.trim().length < 10) {
      setError("برای تعلیق ارسال دیدگاه، دلیل مستند حداقل ۱۰ نویسه‌ای لازم است.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await blockUserFromCommenting(
        selected.author_user_id,
        blockReason.trim(),
        blockExpiry ? new Date(blockExpiry).toISOString() : null,
      );
      const result = await getNewsCommentUserBlocks(selected.author_user_id);
      setUserBlocks(result.items);
      setBlockReason("");
      setBlockExpiry("");
      setNotice("ارسال دیدگاه برای این حساب تعلیق شد؛ دسترسی خواندن خبر و سایر قابلیت‌های حساب تغییر نکرد.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "تعلیق ارسال دیدگاه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function liftUserBlock(blockId: string) {
    if (!selected?.author_user_id) return;
    if (liftReason.trim().length < 10) {
      setError("برای رفع تعلیق، دلیل مستند حداقل ۱۰ نویسه‌ای لازم است.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await liftNewsCommentUserBlock(blockId, liftReason.trim());
      const result = await getNewsCommentUserBlocks(selected.author_user_id);
      setUserBlocks(result.items);
      setLiftReason("");
      setNotice("تعلیق ارسال دیدگاه رفع شد و سابقهٔ آن حفظ شد.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "رفع تعلیق انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function resolveAppeal(appeal: NewsCommentAppeal, status: "accepted" | "rejected") {
    if (appealNote.trim().length < 10) {
      setError("یادداشت داوری اعتراض باید حداقل ۱۰ نویسه باشد.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await reviewNewsCommentAppeal(appeal.id, status, appealNote.trim());
      setAppealNote("");
      setNotice(status === "accepted"
        ? "اعتراض پذیرفته شد؛ دیدگاه فقط به صف بررسی بازگشت و خودکار منتشر نشد."
        : "اعتراض رد شد و تصمیم قبلی حفظ شد.");
      await load();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "رسیدگی به اعتراض انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell comment-moderation-manager">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <span className="eyebrow">Reader community · Human moderation</span>
        <h1>میز نظارت بر دیدگاه‌های خوانندگان</h1>
        <p>دیدگاه‌ها با وضعیت Pending آغاز می‌شوند. گزارش چند کاربر مستقل می‌تواند آن‌ها را موقتاً از نمایش عمومی خارج کند؛ تأیید، رد یا بازگرداندن به صف بررسی فقط با تصمیم ناظر مجاز انجام می‌شود.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Comment queue</span><h2>صف دیدگاه‌ها</h2></div>
          <div className="comment-moderation-toolbar">
            <label>وضعیت
              <select value={queueStatus} onChange={(event) => setQueueStatus(event.target.value as QueueStatus)}>
                {Object.entries(STATUS_LABELS).map(([value, label]) => (
                  <option value={value} key={value}>{label}</option>
                ))}
              </select>
            </label>
            <button type="button" disabled={busy || loading} onClick={() => void refresh()}>تازه‌سازی</button>
          </div>
        </div>

        {loading ? (
          <p className="news-empty">در حال دریافت صف...</p>
        ) : comments.length === 0 ? (
          <p className="news-empty">برای این وضعیت، دیدگاهی وجود ندارد.</p>
        ) : (
          <div className="comment-moderation-list">
            {comments.map((comment) => (
              <button
                type="button"
                key={comment.id}
                className={"comment-moderation-row" + (comment.id === selectedId ? " selected" : "")}
                onClick={() => { setSelectedDetail(null); setSelectedId(comment.id); setReason(""); setError(""); }}
              >
                <span className="comment-moderation-row-main">
                  <strong>{comment.article_title}</strong>
                  <span>{comment.content}</span>
                  <small>{comment.author_email ?? "حساب غیرفعال/حذف‌شده"} · {formatDate(comment.created_at)}</small>
                </span>
                <span className={"comment-moderation-status status-" + comment.status}>
                  {STATUS_LABELS[comment.status]}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>

      {selected && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Selected comment</span><h2>بررسی دیدگاه</h2></div>
            <a href={"/news/" + encodeURIComponent(selected.article_slug)} target="_blank" rel="noreferrer">مشاهدهٔ خبر</a>
          </div>
          <div className="comment-moderation-detail">
            <div><strong>نویسنده:</strong> {selected.author_email ?? "حساب غیرفعال/حذف‌شده"}</div>
            <div><strong>وضعیت:</strong> {STATUS_LABELS[selected.status]}</div>
            <div><strong>گزارش‌های باز:</strong> {selected.report_count}</div>
            <time dateTime={selected.created_at}>{formatDate(selected.created_at)}</time>
            <p>{selected.content}</p>
            {selected.moderation_reason && <small>دلیل قبلی: {selected.moderation_reason}</small>}
          </div>
          {selected.author_user_id && (
            <section className="comment-user-block-panel">
              <div>
                <span className="eyebrow">Scoped account restriction</span>
                <h3>مدیریت محدودیت ارسال دیدگاه</h3>
                <p>این محدودیت فقط ثبت دیدگاه را متوقف می‌کند و حساب خواننده یا دسترسی او به روزنامه را غیرفعال نمی‌کند.</p>
              </div>
              <form className="comment-user-block-form" onSubmit={(event) => {
                event.preventDefault();
                void suspendSelectedAuthor();
              }}>
                <label>دلیل تعلیق
                  <textarea rows={2} maxLength={1200} value={blockReason} onChange={(event) => setBlockReason(event.target.value)} />
                </label>
                <label>زمان پایان (اختیاری؛ خالی = تعلیق بدون انقضای خودکار)
                  <input type="datetime-local" value={blockExpiry} onChange={(event) => setBlockExpiry(event.target.value)} />
                </label>
                <button type="submit" disabled={busy || blockReason.trim().length < 10}>تعلیق ارسال دیدگاه</button>
              </form>
              <div className="comment-user-block-history">
                <strong>تاریخچهٔ تعلیق‌ها</strong>
                {userBlocks.length === 0 ? (
                  <small>برای این کاربر سابقهٔ تعلیق وجود ندارد.</small>
                ) : userBlocks.map((block) => {
                  const expired = block.expires_at !== null && new Date(block.expires_at).getTime() <= Date.now();
                  const active = block.lifted_at === null && !expired;
                  return (
                    <article key={block.id}>
                      <div>
                        <span className={"comment-moderation-status " + (active ? "status-rejected" : "status-approved")}>
                          {active ? "فعال" : block.lifted_at ? "رفع‌شده" : "منقضی"}
                        </span>
                        <small>{block.reason}</small>
                        <small>شروع: {formatDate(block.created_at)} · پایان: {block.expires_at ? formatDate(block.expires_at) : "بدون انقضا"}</small>
                        {block.lifted_at && block.lift_reason && <small>دلیل رفع: {block.lift_reason}</small>}
                      </div>
                      {active && (
                        <div className="comment-user-block-lift">
                          <input aria-label="دلیل رفع تعلیق" placeholder="دلیل رفع تعلیق" value={liftReason} onChange={(event) => setLiftReason(event.target.value)} />
                          <button type="button" disabled={busy || liftReason.trim().length < 10} onClick={() => void liftUserBlock(block.id)}>رفع تعلیق</button>
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            </section>
          )}
          <div className="comment-ai-triage">
            <div>
              <strong>پیشنهاد کمکی هوش مصنوعی</strong>
              <small>دسته‌بندی ریسک و پیشنهاد مسیر بررسی؛ بدون تأیید، رد، پنهان‌سازی یا تعلیق خودکار.</small>
            </div>
            <button type="button" disabled={busy} onClick={() => void requestAiTriage()}>
              {busy ? "در حال ثبت..." : "درخواست پیشنهاد AI"}
            </button>
            {aiTaskId && (
              <p role="status">
                Task: <code>{aiTaskId}</code> · <a href="/newsroom/ai">مشاهدهٔ خروجی در فضای کار AI</a>
              </p>
            )}
          </div>
          <div className="comment-moderation-decision">
            <label>اقدام
              <select value={decision} onChange={(event) => setDecision(event.target.value as Decision)}>
                <option value="approved">تأیید و نمایش عمومی</option>
                <option value="rejected">رد دیدگاه</option>
                <option value="hidden">پنهان‌سازی</option>
                <option value="spam">علامت‌گذاری به‌عنوان هرزنامه</option>
              </select>
            </label>
            <label>دلیل تصمیم
              <textarea rows={3} maxLength={1200} value={reason} onChange={(event) => setReason(event.target.value)}
                placeholder="برای رد، پنهان‌سازی و هرزنامه، دلیل شفاف ثبت کنید." />
            </label>
            <button className="newsroom-primary-button" type="button" disabled={busy || (decision !== "approved" && reason.trim().length < 10)} onClick={() => void applyModeration()}>
              {busy ? "در حال ثبت..." : "ثبت تصمیم و رسیدگی به گزارش‌ها"}
            </button>
          </div>
        </section>
      )}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Reports</span><h2>گزارش‌های باز کاربران</h2></div>
          <span className="comment-moderation-status status-reported">{reports.length} گزارش باز</span>
        </div>
        {reports.length === 0 ? (
          <p className="news-empty">گزارش بازی وجود ندارد.</p>
        ) : (
          <div className="comment-moderation-list">
            {reports.map((report) => (
              <article className="comment-moderation-report" key={report.id}>
                <div>
                  <strong>{report.article_title}</strong>
                  <p>{report.details ?? "بدون شرح تکمیلی"}</p>
                  <small>{REASON_LABELS[report.reason]} · {report.reporter_email ?? "کاربر غیرفعال"} · {formatDate(report.created_at)}</small>
                </div>
                <button type="button" disabled={busy} onClick={async () => {
                  setBusy(true);
                  setError("");
                  try {
                    const detail = await getManagedNewsComment(report.comment_id);
                    setSelectedDetail(detail);
                    setSelectedId(detail.id);
                    setDecision(detail.status === "approved" ? "hidden" : "approved");
                    setReason(detail.status === "approved" ? "گزارش کاربر برای بررسی به ناظر ارجاع شده است." : "");
                  } catch (reason) {
                    setError(reason instanceof ApiError ? reason.message : "دریافت جزئیات دیدگاه ممکن نشد.");
                  } finally {
                    setBusy(false);
                  }
                }}>بازکردن همان دیدگاه برای بررسی</button>
              </article>
            ))}
          </div>
        )}
        <p className="tip-privacy-note">گزارش‌ها جداگانه حذف یا نادیده گرفته نمی‌شوند؛ با تصمیم نهایی روی دیدگاه، تمام گزارش‌های باز مرتبط به‌صورت گروهی actioned یا dismissed می‌شوند و تاریخچه حفظ می‌شود.</p>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Appeals</span><h2>اعتراض‌های در انتظار رسیدگی</h2></div>
          <span className="comment-moderation-status status-pending">{appeals.length} اعتراض</span>
        </div>
        {appeals.length === 0 ? (
          <p className="news-empty">اعتراض در انتظار رسیدگی وجود ندارد.</p>
        ) : (
          <div className="comment-moderation-list">
            {appeals.map((appeal) => (
              <article className="comment-moderation-appeal" key={appeal.id}>
                <div className="comment-moderation-appeal-meta">
                  <strong>{appeal.article_title}</strong>
                  <small>{appeal.appellant_email ?? "کاربر غیرفعال"} · {formatDate(appeal.created_at)}</small>
                </div>
                <p>{appeal.reason}</p>
                <label>یادداشت داوری
                  <textarea rows={2} maxLength={1200} value={appealNote} onChange={(event) => setAppealNote(event.target.value)} />
                </label>
                <div className="comment-moderation-actions">
                  <button type="button" disabled={busy || appealNote.trim().length < 10} onClick={() => void resolveAppeal(appeal, "accepted")}>پذیرش اعتراض و بازگشت به صف بررسی</button>
                  <button type="button" className="comment-moderation-danger" disabled={busy || appealNote.trim().length < 10} onClick={() => void resolveAppeal(appeal, "rejected")}>رد اعتراض</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
