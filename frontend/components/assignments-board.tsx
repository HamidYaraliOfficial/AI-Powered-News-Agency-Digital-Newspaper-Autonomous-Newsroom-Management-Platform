"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  EditorialAssignment,
  EditorialAssignmentArticleOption,
  EditorialAssignmentEvent,
  EditorialAssignmentStatus,
  EditorialAssignmentStaffCandidate,
  EditorialAssignmentType,
  createEditorialAssignment,
  getAssignmentCapabilities,
  getEditorialAssignmentEvents,
  getMyEditorialAssignments,
  refreshAccessToken,
  searchAssignmentArticles,
  searchAssignmentStaff,
  updateEditorialAssignment,
} from "@/lib/api";

const TYPE_LABELS: Record<EditorialAssignmentType, string> = {
  reporting: "گزارش‌نویسی",
  editing: "ویرایش تحریریه",
  copy_edit: "ویرایش زبانی",
  fact_check: "راستی‌آزمایی",
  legal_review: "بررسی حقوقی",
  publication: "آماده‌سازی انتشار",
};

const STATUS_LABELS: Record<EditorialAssignmentStatus, string> = {
  assigned: "تخصیص‌یافته",
  accepted: "پذیرفته‌شده",
  in_progress: "در حال انجام",
  blocked: "متوقف / نیازمند پیگیری",
  completed: "تکمیل‌شده",
  cancelled: "لغوشده",
};

const PRIORITY_LABELS = {
  low: "کم",
  normal: "عادی",
  high: "زیاد",
  urgent: "فوری",
} as const;

const NEXT_ACTIONS: Record<string, Array<Exclude<EditorialAssignmentStatus, "assigned">>> = {
  assigned: ["accepted", "in_progress"],
  accepted: ["in_progress", "blocked", "completed"],
  in_progress: ["blocked", "completed"],
  blocked: ["in_progress"],
};

function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleString("fa-IR") : "بدون مهلت";
}

export function AssignmentsBoard({ initialArticleSlug }: { initialArticleSlug?: string }) {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const [canAssign, setCanAssign] = useState(false);
  const [assignments, setAssignments] = useState<EditorialAssignment[]>([]);
  const [filter, setFilter] = useState<"active" | "all" | EditorialAssignmentStatus>("active");

  const [articleQuery, setArticleQuery] = useState("");
  const [articles, setArticles] = useState<EditorialAssignmentArticleOption[]>([]);
  const [selectedArticle, setSelectedArticle] = useState<EditorialAssignmentArticleOption | null>(null);
  const [assignmentType, setAssignmentType] = useState<EditorialAssignmentType>("reporting");
  const [staffQuery, setStaffQuery] = useState("");
  const [staff, setStaff] = useState<EditorialAssignmentStaffCandidate[]>([]);
  const [selectedStaff, setSelectedStaff] = useState<EditorialAssignmentStaffCandidate | null>(null);
  const [priority, setPriority] = useState<"low" | "normal" | "high" | "urgent">("normal");
  const [dueAt, setDueAt] = useState("");
  const [note, setNote] = useState("");
  const [expandedEvents, setExpandedEvents] = useState<Record<string, EditorialAssignmentEvent[]>>({});

  async function reload() {
    const status = filter === "active" || filter === "all" ? undefined : filter;
    const rows = await getMyEditorialAssignments(status);
    setAssignments(
      filter === "active"
        ? rows.filter((item) => !["completed", "cancelled"].includes(item.status))
        : rows,
    );
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await refreshAccessToken();
        const [capability] = await Promise.all([getAssignmentCapabilities()]);
        if (!active) return;
        setCanAssign(capability.can_assign);
        if (initialArticleSlug && capability.can_assign) {
          const candidates = await searchAssignmentArticles(initialArticleSlug);
          if (!active) return;
          setArticleQuery(initialArticleSlug);
          setArticles(candidates);
          const match = candidates.find((candidate) => candidate.slug === initialArticleSlug);
          if (match) setSelectedArticle(match);
          else setMessage("خبر موردنظر برای تخصیص پیدا نشد؛ فهرست نتایج را بررسی کنید.");
        }
        await reload();
      } catch (error) {
        if (active) {
          setFailed(true);
          setMessage(
            error instanceof ApiError && error.status === 401
              ? "برای مشاهدهٔ وظایف ابتدا وارد حساب کاربری شوید."
              : error instanceof ApiError
                ? error.message
                : "دریافت اطلاعات وظایف ممکن نشد.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    void reload().catch(() => undefined);
  }, [filter]);

  async function findArticles(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (articleQuery.trim().length < 2) return;
    setSaving(true);
    setMessage("");
    try {
      setArticles(await searchAssignmentArticles(articleQuery.trim()));
      setSelectedArticle(null);
      setSelectedStaff(null);
      setStaff([]);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "جست‌وجوی خبرها ناموفق بود.");
    } finally {
      setSaving(false);
    }
  }

  async function findStaff(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (staffQuery.trim().length < 2) return;
    setSaving(true);
    setMessage("");
    try {
      setStaff(await searchAssignmentStaff(assignmentType, staffQuery.trim()));
      setSelectedStaff(null);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "جست‌وجوی اعضای واجد صلاحیت انجام نشد.");
    } finally {
      setSaving(false);
    }
  }

  async function createAssignment() {
    if (!selectedArticle || !selectedStaff) {
      setMessage("ابتدا خبر و عضو واجد صلاحیت را انتخاب کنید.");
      return;
    }
    setSaving(true);
    setMessage("");
    try {
      await createEditorialAssignment(selectedArticle.id, {
        assigned_to_user_id: selectedStaff.id,
        assignment_type: assignmentType,
        priority,
        due_at: dueAt ? new Date(dueAt).toISOString() : null,
        note: note.trim() || null,
      });
      setSelectedArticle(null);
      setArticles([]);
      setArticleQuery("");
      setSelectedStaff(null);
      setStaff([]);
      setStaffQuery("");
      setDueAt("");
      setNote("");
      setMessage("وظیفه با موفقیت تخصیص یافت.");
      await reload();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تخصیص وظیفه انجام نشد.");
    } finally {
      setSaving(false);
    }
  }

  async function changeStatus(
    assignment: EditorialAssignment,
    nextStatus: Exclude<EditorialAssignmentStatus, "assigned">,
  ) {
    setSaving(true);
    setMessage("");
    try {
      await updateEditorialAssignment(assignment.id, nextStatus);
      await reload();
      setMessage("وضعیت وظیفه به‌روزرسانی شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تغییر وضعیت وظیفه انجام نشد.");
    } finally {
      setSaving(false);
    }
  }

  async function toggleEvents(assignmentId: string) {
    if (expandedEvents[assignmentId]) {
      setExpandedEvents((current) => {
        const next = { ...current };
        delete next[assignmentId];
        return next;
      });
      return;
    }
    try {
      const events = await getEditorialAssignmentEvents(assignmentId);
      setExpandedEvents((current) => ({ ...current, [assignmentId]: events }));
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تاریخچهٔ وظیفه قابل دریافت نیست.");
    }
  }

  return (
    <main className="site-shell assignments-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Editorial task management</span>
        <h1>وظایف و تخصیص‌های تحریریه</h1>
        <p>وظایف بر اساس عضو مسئول، نوع کار، اولویت و مهلت پیگیری می‌شوند. تغییر وضعیت‌ها در تاریخچهٔ هر وظیفه ثبت می‌شود.</p>
      </header>

      {message && <p className={failed ? "news-error" : "newsroom-feedback"} role="status">{message}</p>}

      {canAssign && (
        <section className="newsroom-panel assignment-create-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Assignment manager</span><h2>تخصیص وظیفهٔ جدید</h2></div>
          </div>
          <div className="assignment-create-form">
            <div className="assignment-field">
              <label htmlFor="assignment-article-query">جست‌وجوی خبر بر اساس عنوان یا شناسه</label>
              <form onSubmit={findArticles} className="assignment-inline-search">
                <input id="assignment-article-query" value={articleQuery} onChange={(event) => setArticleQuery(event.target.value)} minLength={2} placeholder="عنوان یا slug خبر..." />
                <button type="submit" disabled={saving || articleQuery.trim().length < 2}>جست‌وجو</button>
              </form>
              {articles.length > 0 && (
                <div className="assignment-choice-list">
                  {articles.map((article) => (
                    <button
                      type="button"
                      key={article.id}
                      className={selectedArticle?.id === article.id ? "assignment-choice selected" : "assignment-choice"}
                      onClick={() => setSelectedArticle(article)}
                    >
                      <strong>{article.title}</strong>
                      <small>{article.slug} · {article.status} · نسخه {article.current_version_number}</small>
                    </button>
                  ))}
                </div>
              )}
              {selectedArticle && <p className="assignment-selected-note">خبر انتخاب‌شده: {selectedArticle.title}</p>}
            </div>

            <div className="assignment-form-grid">
              <label>
                نوع وظیفه
                <select value={assignmentType} onChange={(event) => { setAssignmentType(event.target.value as EditorialAssignmentType); setStaff([]); setSelectedStaff(null); }}>
                  {Object.entries(TYPE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
              <label>
                اولویت
                <select value={priority} onChange={(event) => setPriority(event.target.value as typeof priority)}>
                  {Object.entries(PRIORITY_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
              <label>
                مهلت انجام
                <input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} />
              </label>
            </div>

            <div className="assignment-field">
              <label htmlFor="assignment-staff-query">جست‌وجوی عضو واجد صلاحیت با ایمیل</label>
              <form onSubmit={findStaff} className="assignment-inline-search">
                <input id="assignment-staff-query" value={staffQuery} onChange={(event) => setStaffQuery(event.target.value)} minLength={2} placeholder="حداقل دو نویسه از ایمیل..." />
                <button type="submit" disabled={saving || staffQuery.trim().length < 2}>یافتن همکار</button>
              </form>
              {staff.length > 0 && (
                <div className="assignment-choice-list">
                  {staff.map((candidate) => (
                    <button
                      type="button"
                      key={candidate.id}
                      className={selectedStaff?.id === candidate.id ? "assignment-choice selected" : "assignment-choice"}
                      onClick={() => setSelectedStaff(candidate)}
                    >
                      <strong>{candidate.email}</strong>
                      <small>{candidate.roles.join(" · ")}</small>
                    </button>
                  ))}
                </div>
              )}
              {selectedStaff && <p className="assignment-selected-note">مسئول انتخاب‌شده: {selectedStaff.email}</p>}
            </div>

            <label>
              توضیح برای مسئول
              <textarea rows={3} value={note} onChange={(event) => setNote(event.target.value)} maxLength={5000} placeholder="شرح خروجی مورد انتظار، محدودیت‌ها و نکات تحریریه..." />
            </label>
            <button type="button" className="newsroom-primary-button" disabled={saving || !selectedArticle || !selectedStaff} onClick={() => void createAssignment()}>ثبت تخصیص</button>
          </div>
        </section>
      )}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading assignment-list-heading">
          <div><span className="eyebrow">My workload</span><h2>وظایف من</h2></div>
          <select value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)} aria-label="فیلتر وضعیت وظایف">
            <option value="active">فعال</option>
            <option value="all">همه</option>
            <option value="assigned">تخصیص‌یافته</option>
            <option value="accepted">پذیرفته‌شده</option>
            <option value="in_progress">در حال انجام</option>
            <option value="blocked">متوقف</option>
            <option value="completed">تکمیل‌شده</option>
            <option value="cancelled">لغوشده</option>
          </select>
        </div>

        {loading ? (
          <p className="news-empty">در حال بارگذاری وظایف...</p>
        ) : assignments.length === 0 ? (
          <p className="news-empty">وظیفه‌ای برای نمایش وجود ندارد.</p>
        ) : (
          <div className="assignment-task-list">
            {assignments.map((assignment) => {
              const nextActions = NEXT_ACTIONS[assignment.status] ?? [];
              return (
                <article className="assignment-task-card" key={assignment.id}>
                  <div className="assignment-task-main">
                    <div className="assignment-task-title">
                      <span className="eyebrow">{TYPE_LABELS[assignment.assignment_type]}</span>
                      <a href={"/news/" + assignment.article_slug}><h3>{assignment.article_title}</h3></a>
                      <small>{assignment.article_slug}</small>
                    </div>
                    <div className="assignment-task-meta">
                      <span className={"assignment-status status-" + assignment.status}>{STATUS_LABELS[assignment.status]}</span>
                      <span>اولویت: {PRIORITY_LABELS[assignment.priority]}</span>
                      <span>مهلت: {formatDate(assignment.due_at)}</span>
                    </div>
                  </div>
                  {assignment.note && <p className="assignment-task-note">{assignment.note}</p>}
                  <div className="assignment-task-footer">
                    <small>تخصیص‌دهنده: {assignment.assigned_by_email}</small>
                    <div>
                      {nextActions.map((nextStatus) => (
                        <button key={nextStatus} type="button" disabled={saving} onClick={() => void changeStatus(assignment, nextStatus)}>
                          {nextStatus === "accepted" ? "پذیرش" : nextStatus === "in_progress" ? "شروع / ادامه" : nextStatus === "blocked" ? "اعلام مانع" : "تکمیل"}
                        </button>
                      ))}
                      <button type="button" onClick={() => void toggleEvents(assignment.id)}>تاریخچه</button>
                    </div>
                  </div>
                  {expandedEvents[assignment.id] && (
                    <ol className="assignment-event-list">
                      {expandedEvents[assignment.id].map((event) => (
                        <li key={event.id}>
                          <strong>{event.to_status ? STATUS_LABELS[event.to_status as EditorialAssignmentStatus] ?? event.to_status : event.event_type}</strong>
                          <time>{formatDate(event.created_at)}</time>
                          {event.note && <p>{event.note}</p>}
                        </li>
                      ))}
                    </ol>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
      <footer className="site-footer"><a className="footer-brand" href="/">دیدبان.</a><p>تخصیص شفاف کار، مسئولیت مشخص و تاریخچهٔ قابل پیگیری.</p></footer>
    </main>
  );
}
