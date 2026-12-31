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
  NewsEditorialDetail,
  getNewsEditorialDetail,
  publishNews,
  refreshAccessToken,
  submitNews,
  getNewsTipInbox,
  getNewsTipPrivateDetail,
  updateNewsTipStatus,
  NewsTipQueueItem,
  NewsTipPrivateDetail,
  NewsTipStatusCode,
  AuditEvent,
  getAuditEvents,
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
  const [editorialDetail, setEditorialDetail] = useState<NewsEditorialDetail | null>(null);
  const [tips, setTips] = useState<NewsTipQueueItem[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [privateTip, setPrivateTip] = useState<NewsTipPrivateDetail | null>(null);
  const [editingTipId, setEditingTipId] = useState<string | null>(null);
  const [tipStatusChoice, setTipStatusChoice] = useState<Exclude<NewsTipStatusCode, "received">>("initial_review");
  const [tipPublicNote, setTipPublicNote] = useState("");
  const [tipInternalNote, setTipInternalNote] = useState("");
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
      const [submittedItems, approvedItems, tipItems] = await Promise.all([
        getEditorialQueue("submitted"),
        getEditorialQueue("approved"),
        getNewsTipInbox(),
      ]);
      setPending(submittedItems);
      setApproved(approvedItems);
      setTips(tipItems);
      if (currentUser.role === "super_admin") {
        setAuditEvents(await getAuditEvents(30).catch(() => []));
      }
    } else {
      setPending([]);
      setApproved([]);
      setTips([]);
      setAuditEvents([]);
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



  async function showEditorialDetail(articleId: string) {
    setBusy(true);
    setMessage("");
    try {
      const detail = await getNewsEditorialDetail(articleId);
      setEditorialDetail(detail);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "دریافت پروندهٔ تحریریه ممکن نشد.");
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



  function openTipEditor(tip: NewsTipQueueItem) {
    setEditingTipId(tip.id);
    setTipStatusChoice(tip.status === "received" ? "initial_review" : tip.status);
    setTipPublicNote("");
    setTipInternalNote("");
  }

  async function saveTipStatus(tipId: string) {
    setBusy(true);
    setMessage("");
    try {
      await updateNewsTipStatus(tipId, tipStatusChoice, tipPublicNote, tipInternalNote);
      setMessage("وضعیت سوژه به‌روزرسانی شد.");
      setEditingTipId(null);
      setTipPublicNote("");
      setTipInternalNote("");
      await reload();
      if (privateTip?.id === tipId) {
        const refreshed = await getNewsTipPrivateDetail(tipId);
        setPrivateTip(refreshed);
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "به‌روزرسانی سوژه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function showPrivateTip(tipId: string) {
    setBusy(true);
    setMessage("");
    try {
      const detail = await getNewsTipPrivateDetail(tipId);
      setPrivateTip(detail);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "دریافت جزئیات محرمانه انجام نشد.");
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
                    <button disabled={busy} onClick={() => showEditorialDetail(item.id)}>پرونده و منابع</button>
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





      {editorialDetail && (
        <section className="newsroom-panel newsroom-editorial-detail">
          <div className="newsroom-panel-heading">
            <div>
              <span className="eyebrow">Editorial dossier · versioned review</span>
              <h2>{editorialDetail.article.title}</h2>
            </div>
            <button type="button" onClick={() => setEditorialDetail(null)}>بستن پرونده</button>
          </div>
          <p className="editorial-detail-summary">{editorialDetail.article.summary}</p>
          <div className="editorial-detail-body">{editorialDetail.article.body}</div>
          <div className="editorial-detail-subheading">منابع ثبت‌شده ({editorialDetail.sources.length})</div>
          {editorialDetail.sources.length === 0 ? (
            <p className="news-empty">منبعی ثبت نشده است.</p>
          ) : (
            <ul className="editorial-source-list">
              {editorialDetail.sources.map((source) => (
                <li key={source.id}>
                  <a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a>
                  <span>{source.source_type}</span>
                  {source.note && <p>{source.note}</p>}
                </li>
              ))}
            </ul>
          )}
          <div className="editorial-detail-subheading">نسخه‌های خبر</div>
          <div className="editorial-version-list">
            {editorialDetail.versions.map((version) => (
              <article key={version.version_number}>
                <strong>نسخه {version.version_number}</strong>
                <span>{version.edit_note || "بدون یادداشت ویرایش"}</span>
                <small>{new Date(version.created_at).toLocaleString("fa-IR")}</small>
              </article>
            ))}
          </div>
          <div className="editorial-detail-subheading">تاریخچهٔ تصمیم‌ها</div>
          {editorialDetail.approvals.length === 0 ? (
            <p className="news-empty">هنوز تصمیمی ثبت نشده است.</p>
          ) : (
            <ul className="editorial-source-list">
              {editorialDetail.approvals.map((approval) => (
                <li key={approval.id}>
                  <strong>نسخه {approval.version_number} · {statusLabel(approval.decision)}</strong>
                  <span>{approval.note || "بدون یادداشت"}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {canReview && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Reader submissions</span><h2>صندوق سوژه‌های مخاطبان</h2></div>
            <span className="newsroom-count">{tips.length} پرونده</span>
          </div>
          {tips.length === 0 ? <p className="news-empty">سوژهٔ جدیدی در صندوق نیست.</p> : (
            <div className="newsroom-list">
              {tips.map((tip) => (
                <article className="newsroom-review-item" key={tip.id}>
                  <div className="newsroom-tip-summary">
                    <span className="newsroom-status status-submitted">{statusLabel(tip.status)}</span>
                    <h3>{tip.title || "سوژهٔ محرمانه"}</h3>
                    <p>{tip.confidentiality ? "هویت و شرح سوژه محرمانه است." : "اطلاعات عمومی سوژه"}</p>
                    <small>{tip.category || "بدون دسته‌بندی"} · {new Date(tip.created_at).toLocaleDateString("fa-IR")}</small>
                  </div>
                  <div className="newsroom-actions">
                    <button disabled={busy} onClick={() => openTipEditor(tip)}>تغییر وضعیت</button>
                    {user.role === "super_admin" && (
                      <button disabled={busy} onClick={() => showPrivateTip(tip.id)}>جزئیات محرمانه</button>
                    )}
                  </div>
                  {editingTipId === tip.id && (
                    <div className="newsroom-tip-editor">
                      <label>وضعیت جدید
                        <select value={tipStatusChoice} onChange={(event) => setTipStatusChoice(event.target.value as Exclude<NewsTipStatusCode, "received">)}>
                          <option value="initial_review">بررسی اولیه</option>
                          <option value="assigned">ارجاع‌شده</option>
                          <option value="under_investigation">در حال بررسی</option>
                          <option value="more_information_required">نیازمند اطلاعات بیشتر</option>
                          <option value="accepted">پذیرفته‌شده</option>
                          <option value="rejected">ردشده</option>
                          <option value="closed">بسته‌شده</option>
                        </select>
                      </label>
                      <label>یادداشت قابل مشاهده برای ارسال‌کننده
                        <textarea rows={2} maxLength={1000} value={tipPublicNote} onChange={(event) => setTipPublicNote(event.target.value)} />
                      </label>
                      <label>یادداشت داخلی تحریریه
                        <textarea rows={2} maxLength={10000} value={tipInternalNote} onChange={(event) => setTipInternalNote(event.target.value)} />
                      </label>
                      <div className="newsroom-actions">
                        <button disabled={busy} onClick={() => saveTipStatus(tip.id)}>ذخیره وضعیت</button>
                        <button disabled={busy} onClick={() => setEditingTipId(null)}>انصراف</button>
                      </div>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
          {privateTip && user.role === "super_admin" && (
            <div className="newsroom-private-tip">
              <div className="newsroom-panel-heading">
                <div><span className="eyebrow">Restricted access · super admin</span><h3>جزئیات محرمانهٔ سوژه</h3></div>
                <button onClick={() => setPrivateTip(null)}>بستن</button>
              </div>
              <dl>
                <dt>عنوان</dt><dd>{privateTip.title}</dd>
                <dt>نام ارسال‌کننده</dt><dd>{privateTip.reporter_name || "ارائه نشده"}</dd>
                <dt>ایمیل تماس</dt><dd>{privateTip.contact_email || "ارائه نشده"}</dd>
                <dt>مکان</dt><dd>{privateTip.event_location || "ارائه نشده"}</dd>
                <dt>شرح</dt><dd className="private-tip-description">{privateTip.description}</dd>
                <dt>یادداشت داخلی</dt><dd>{privateTip.internal_note || "یادداشتی ثبت نشده است."}</dd>
              </dl>
            </div>
          )}
        </section>
      )}




      {user.role === "super_admin" && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Security & governance</span><h2>گزارش رویدادهای سیستمی</h2></div>
            <span className="newsroom-count">{auditEvents.length} رویداد اخیر</span>
          </div>
          {auditEvents.length === 0 ? <p className="news-empty">رویدادی برای نمایش وجود ندارد.</p> : (
            <div className="audit-event-list">
              {auditEvents.map((event) => (
                <article className="audit-event-item" key={event.id}>
                  <div>
                    <strong>{event.action}</strong>
                    <span>{event.resource_type}{event.resource_id ? " · " + event.resource_id : ""}</span>
                    <small>{event.actor_type === "anonymous" ? "مخاطب ناشناس" : event.actor_user_id || "سامانه"}</small>
                  </div>
                  <div className="audit-event-meta">
                    <span className={"audit-outcome outcome-" + event.outcome}>{event.outcome}</span>
                    <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString("fa-IR")}</time>
                    <small>{Object.keys(event.metadata_json).length ? JSON.stringify(event.metadata_json) : "بدون فراداده"}</small>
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
