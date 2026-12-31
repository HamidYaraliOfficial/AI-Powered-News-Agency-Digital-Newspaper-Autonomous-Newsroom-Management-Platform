"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  addNewsSource,
  ApiError,
  ApiUser,
  createNewsDraft,
  decideNews,
  getEditorialQueue,
  getMyDrafts,
  NewsDraftItem,
  publishNews,
  refreshAccessToken,
  submitNews,
} from "@/lib/api";

const AUTHOR_ROLES = ["reporter", "section_editor", "editor_in_chief", "super_admin"];
const EDITOR_ROLES = ["section_editor", "editor_in_chief", "super_admin"];
const PUBLISH_ROLES = ["editor_in_chief", "super_admin"];

function roleLabel(role: string): string {
  const labels: Record<string, string> = {
    reader: "خواننده",
    reporter: "خبرنگار",
    section_editor: "دبیر سرویس",
    editor_in_chief: "سردبیر ارشد",
    super_admin: "مدیر کل",
  };
  return labels[role] ?? role;
}

function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    draft: "پیش‌نویس",
    submitted: "در انتظار بررسی",
    approved: "تأییدشده",
    revision_required: "نیازمند اصلاح",
    rejected: "ردشده",
    published: "منتشرشده",
  };
  return labels[status] ?? status;
}

export function NewsroomDashboard() {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [mine, setMine] = useState<NewsDraftItem[]>([]);
  const [pending, setPending] = useState<NewsDraftItem[]>([]);
  const [approved, setApproved] = useState<NewsDraftItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [summary, setSummary] = useState("");
  const [body, setBody] = useState("");
  const [sourceTitle, setSourceTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [sourceNote, setSourceNote] = useState("");

  async function loadWorkspace(currentUser: ApiUser) {
    const ownItems = await getMyDrafts();
    setMine(ownItems);
    if (EDITOR_ROLES.includes(currentUser.role)) {
      const [submittedItems, approvedItems] = await Promise.all([
        getEditorialQueue("submitted"),
        getEditorialQueue("approved"),
      ]);
      setPending(submittedItems);
      setApproved(approvedItems);
    } else {
      setPending([]);
      setApproved([]);
    }
  }

  useEffect(() => {
    let active = true;
    refreshAccessToken()
      .then(async (currentUser) => {
        if (!active) return;
        setUser(currentUser);
        await loadWorkspace(currentUser);
      })
      .catch(() => {
        if (active) setMessage("برای ورود به فضای تحریریه باید ابتدا وارد حساب کاربری شوید.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function reload() {
    if (!user) return;
    await loadWorkspace(user);
  }

  async function createAndSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const draft = await createNewsDraft({
        slug,
        title,
        subtitle: subtitle || null,
        summary,
        body,
        edit_note: "Initial newsroom draft",
      });
      await addNewsSource(draft.id, {
        title: sourceTitle,
        url: sourceUrl,
        source_type: "other",
        note: sourceNote || undefined,
      });
      const submittedItem = await submitNews(draft.id);
      setMessage("خبر با منبع ثبت شد و برای بررسی دبیرخانه ارسال شد.");
      setTitle("");
      setSlug("");
      setSubtitle("");
      setSummary("");
      setBody("");
      setSourceTitle("");
      setSourceUrl("");
      setSourceNote("");
      setFormOpen(false);
      await reload();
      setMine((current) => [submittedItem, ...current.filter((item) => item.id !== submittedItem.id)]);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ثبت خبر کامل نشد. وضعیت پیش‌نویس را بررسی کنید.");
      await reload().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  async function editorialDecision(articleId: string, decision: "approved" | "revision_required" | "rejected") {
    const note = decision === "approved" ? "Reviewed by newsroom editor." : "Please review the editorial feedback.";
    setBusy(true);
    setMessage("");
    try {
      await decideNews(articleId, decision, note);
      setMessage("تصمیم تحریریه ثبت شد.");
      await reload();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ثبت تصمیم با خطا مواجه شد.");
    } finally {
      setBusy(false);
    }
  }

  async function publish(articleId: string) {
    setBusy(true);
    setMessage("");
    try {
      await publishNews(articleId);
      setMessage("خبر منتشر شد.");
      await reload();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "انتشار خبر انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main className="newsroom-shell"><p className="news-empty">در حال بررسی نشست و دریافت فضای تحریریه...</p></main>;
  }

  if (!user) {
    return (
      <main className="newsroom-shell">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <section className="newsroom-empty">
          <span className="eyebrow">فضای کاری تحریریه</span>
          <h1>ورود لازم است</h1>
          <p>{message || "برای ادامه وارد حساب کاربری شوید."}</p>
          <a className="newsroom-primary-link" href="/login">ورود به حساب</a>
        </section>
      </main>
    );
  }

  const canWrite = AUTHOR_ROLES.includes(user.role);
  const canReview = EDITOR_ROLES.includes(user.role);
  const canPublish = PUBLISH_ROLES.includes(user.role);

  if (!canWrite && !canReview) {
    return (
      <main className="newsroom-shell">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <section className="newsroom-empty">
          <span className="eyebrow">دسترسی محدود</span>
          <h1>فضای تحریریه برای این حساب فعال نیست</h1>
          <p>نقش فعلی شما «{roleLabel(user.role)}» است. دسترسی تحریریه باید توسط مدیر مجاز از مسیر عملیاتی تعیین شود.</p>
        </section>
      </main>
    );
  }

  return (
    <main className="newsroom-shell">
      <header className="newsroom-header">
        <div>
          <a className="auth-back" href="/">← بازگشت به روزنامه</a>
          <span className="eyebrow">Newsroom Workspace</span>
          <h1>میز تحریریه</h1>
          <p>{user.email} · {roleLabel(user.role)}</p>
        </div>
        {canWrite && (
          <button className="newsroom-primary-button" type="button" onClick={() => setFormOpen((value) => !value)}>
            {formOpen ? "بستن فرم" : "ثبت مأموریت خبری"}
          </button>
        )}
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      {formOpen && canWrite && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">گزارش تازه</span><h2>ایجاد و ارسال پیش‌نویس</h2></div>
            <span className="newsroom-note">ثبت حداقل یک منبع الزامی است</span>
          </div>
          <form className="newsroom-form" onSubmit={createAndSubmit}>
            <div className="newsroom-form-grid">
              <label>عنوان خبر<input required minLength={8} maxLength={300} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
              <label>شناسهٔ انگلیسی خبر (slug)<input required pattern="[a-z0-9]+(-[a-z0-9]+)*" minLength={3} maxLength={160} dir="ltr" value={slug} onChange={(event) => setSlug(event.target.value)} placeholder="example-news-story" /></label>
              <label className="full-span">زیرعنوان<input maxLength={500} value={subtitle} onChange={(event) => setSubtitle(event.target.value)} /></label>
              <label className="full-span">خلاصهٔ خبر<textarea required minLength={20} maxLength={3000} rows={3} value={summary} onChange={(event) => setSummary(event.target.value)} /></label>
              <label className="full-span">متن خبر<textarea required minLength={50} maxLength={100000} rows={8} value={body} onChange={(event) => setBody(event.target.value)} /></label>
            </div>
            <div className="newsroom-source-block">
              <h3>منبع اولیه</h3>
              <div className="newsroom-form-grid">
                <label>عنوان منبع<input required minLength={2} maxLength={250} value={sourceTitle} onChange={(event) => setSourceTitle(event.target.value)} /></label>
                <label>نشانی منبع<input required type="url" dir="ltr" value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} placeholder="https://example.com/source" /></label>
                <label className="full-span">یادداشت دربارهٔ منبع<textarea rows={2} maxLength={5000} value={sourceNote} onChange={(event) => setSourceNote(event.target.value)} /></label>
              </div>
              <p>ثبت نشانی منبع به‌معنای راستی‌آزمایی صحت خبر نیست؛ بررسی مستقل شواهد در مراحل بعدی گردش کار انجام می‌شود.</p>
            </div>
            <button className="newsroom-primary-button" type="submit" disabled={busy}>
              {busy ? "در حال ثبت..." : "ثبت منبع و ارسال برای بررسی"}
            </button>
          </form>
        </section>
      )}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">My workspace</span><h2>خبرهای من</h2></div>
          <span className="newsroom-count">{mine.length} پرونده</span>
        </div>
        {mine.length === 0 ? <p className="news-empty">هنوز پرونده‌ای برای این حساب ثبت نشده است.</p> : (
          <div className="newsroom-list">
            {mine.map((item) => (
              <article className="newsroom-item" key={item.id}>
                <div><span className={"newsroom-status status-" + item.status}>{statusLabel(item.status)}</span><h3>{item.title}</h3><p>/{item.slug} · نسخه {item.current_version_number}</p></div>
                <time dateTime={item.updated_at}>{new Date(item.updated_at).toLocaleDateString("fa-IR")}</time>
              </article>
            ))}
          </div>
        )}
      </section>

      {canReview && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Editorial review</span><h2>صف بررسی دبیرخانه</h2></div>
            <span className="newsroom-count">{pending.length} مورد</span>
          </div>
          {pending.length === 0 ? <p className="news-empty">خبر جدیدی در صف بررسی نیست.</p> : (
            <div className="newsroom-list">
              {pending.map((item) => (
                <article className="newsroom-review-item" key={item.id}>
                  <div><span className="newsroom-status status-submitted">در انتظار بررسی</span><h3>{item.title}</h3><p>{item.summary}</p><small>نویسنده: {item.author_user_id} · نسخه {item.current_version_number}</small></div>
                  <div className="newsroom-actions">
                    <button disabled={busy} onClick={() => editorialDecision(item.id, "approved")}>تأیید</button>
                    <button disabled={busy} onClick={() => editorialDecision(item.id, "revision_required")}>درخواست اصلاح</button>
                    <button disabled={busy} onClick={() => editorialDecision(item.id, "rejected")}>رد خبر</button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {canPublish && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Publishing gate</span><h2>آمادهٔ انتشار</h2></div>
            <span className="newsroom-count">{approved.length} مورد</span>
          </div>
          {approved.length === 0 ? <p className="news-empty">خبر تأییدشده‌ای در انتظار انتشار نیست.</p> : (
            <div className="newsroom-list">
              {approved.map((item) => (
                <article className="newsroom-review-item" key={item.id}>
                  <div><span className="newsroom-status status-approved">تأییدشده</span><h3>{item.title}</h3><p>{item.summary}</p><small>نسخهٔ قابل انتشار: {item.current_version_number}</small></div>
                  <button className="newsroom-primary-button" disabled={busy} onClick={() => publish(item.id)}>انتشار نسخهٔ تأییدشده</button>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
