"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  addNewsSource,
  scheduleNews,
  cancelNewsSchedule,
  unpublishNews,
  startNewsCorrection,
  retractNews,
  ApiError,
  ApiUser,
  createNewsDraft,
  decideNews,
  getEditorialQueue,
  getLifecycleNews,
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
  getMyRoles,
  NewsRiskLevel,
  FactCheckDecision,
  LegalReviewDecision,
  updateNewsRisk,
  getFactCheckQueue,
  getLegalReviewQueue,
  submitFactCheck,
  submitLegalReview,
  reviewNewsSource,
  updateNewsSourceLifecycle,
} from "@/lib/api";

const AUTHOR_ROLES = ["reporter", "section_editor", "editor_in_chief", "super_admin"];
const EDITOR_ROLES = ["section_editor", "editor_in_chief", "super_admin"];
const PUBLISH_ROLES = ["editor_in_chief", "super_admin"];
const FACT_CHECK_ROLES = ["fact_checker", "editor_in_chief", "super_admin"];
const LEGAL_REVIEW_ROLES = ["legal_reviewer", "editor_in_chief", "super_admin"];

function roleLabel(role: string): string {
  const labels: Record<string, string> = {
    reader: "خواننده",
    reporter: "خبرنگار",
    section_editor: "دبیر سرویس",
    editor_in_chief: "سردبیر ارشد",
    super_admin: "مدیر کل",
    fact_checker: "راستی‌آزما",
    legal_reviewer: "بازبین حقوقی",
  };
  return labels[role] ?? role;
}

function riskLabel(risk: string): string {
  const labels: Record<string, string> = {
    routine: "عادی",
    sensitive: "حساس",
    high: "پرریسک",
  };
  return labels[risk] ?? risk;
}

function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    draft: "پیش‌نویس",
    submitted: "در انتظار بررسی",
    approved: "تأییدشده",
    revision_required: "نیازمند اصلاح",
    rejected: "ردشده",
    published: "منتشرشده",
    scheduled: "زمان‌بندی‌شده",
    unpublished: "از انتشار خارج‌شده",
    retracted: "ابطال‌شده",
    correction_draft: "پیش‌نویس اصلاحیه",
    correction_submitted: "اصلاحیه در انتظار بررسی",
    correction_approved: "اصلاحیه تأییدشده",
    correction_revision_required: "اصلاحیه نیازمند اصلاح",
    correction_rejected: "اصلاحیه ردشده",
    verified: "راستی‌آزمایی‌شده",
    disputed: "مورد اختلاف",
    cleared: "تأیید حقوقی",
    hold: "توقف حقوقی",
    active: "فعال",
    archived: "آرشیوشده",
    superseded: "جایگزین‌شده",
    unavailable: "غیرقابل دسترس",
    needs_more_evidence: "نیازمند شواهد بیشتر",
  };
  return labels[status] ?? status;
}

export function NewsroomDashboard() {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [activeRoles, setActiveRoles] = useState<string[]>([]);
  const [mine, setMine] = useState<NewsDraftItem[]>([]);
  const [pending, setPending] = useState<NewsDraftItem[]>([]);
  const [approved, setApproved] = useState<NewsDraftItem[]>([]);
  const [lifecycleItems, setLifecycleItems] = useState<NewsDraftItem[]>([]);
  const [factQueue, setFactQueue] = useState<NewsDraftItem[]>([]);
  const [legalQueue, setLegalQueue] = useState<NewsDraftItem[]>([]);
  const [riskLevel, setRiskLevel] = useState<NewsRiskLevel>("routine");
  const [riskRationale, setRiskRationale] = useState("");
  const [factFormArticleId, setFactFormArticleId] = useState<string | null>(null);
  const [factClaim, setFactClaim] = useState("");
  const [factSourceTitle, setFactSourceTitle] = useState("");
  const [factSourceUrl, setFactSourceUrl] = useState("");
  const [factFinding, setFactFinding] = useState("");
  const [factNote, setFactNote] = useState("");
  const [factDecision, setFactDecision] = useState<FactCheckDecision>("verified");
  const [legalFormArticleId, setLegalFormArticleId] = useState<string | null>(null);
  const [legalArea, setLegalArea] = useState("privacy");
  const [legalRationale, setLegalRationale] = useState("");
  const [legalDecision, setLegalDecision] = useState<LegalReviewDecision>("cleared");
  const [editorialDetail, setEditorialDetail] = useState<NewsEditorialDetail | null>(null);
  const [sourceReviewFormId, setSourceReviewFormId] = useState<string | null>(null);
  const [sourceReviewDecision, setSourceReviewDecision] = useState<"verified" | "disputed" | "needs_more_evidence" | "unavailable">("verified");
  const [sourceReviewMethod, setSourceReviewMethod] = useState<"primary_document" | "official_record" | "direct_contact" | "cross_source_corroboration" | "archived_copy" | "other">("primary_document");
  const [sourceReviewEvidence, setSourceReviewEvidence] = useState("");
  const [sourceLifecycleFormId, setSourceLifecycleFormId] = useState<string | null>(null);
  const [sourceLifecycleStatus, setSourceLifecycleStatus] = useState<"active" | "disputed" | "unavailable" | "archived" | "superseded">("archived");
  const [sourceLifecycleReason, setSourceLifecycleReason] = useState("");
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
  const [scheduleAt, setScheduleAt] = useState("");
  const [lifecycleReason, setLifecycleReason] = useState("");
  const [correctionTitle, setCorrectionTitle] = useState("");
  const [correctionSubtitle, setCorrectionSubtitle] = useState("");
  const [correctionSummary, setCorrectionSummary] = useState("");
  const [correctionBody, setCorrectionBody] = useState("");
  const [correctionNote, setCorrectionNote] = useState("");


  async function loadWorkspace(currentUser: ApiUser) {
    const ownItems = await getMyDrafts();
    setMine(ownItems);

    if (EDITOR_ROLES.includes(currentUser.role)) {
      const [submittedItems, approvedItems, tipItems, lifecycleRows] = await Promise.all([
        getEditorialQueue("submitted"),
        getEditorialQueue("approved"),
        getNewsTipInbox(),
        getLifecycleNews(),
      ]);
      setPending(submittedItems);
      setApproved(approvedItems);
      setTips(tipItems);
      setLifecycleItems(lifecycleRows);
    } else {
      setPending([]);
      setApproved([]);
      setLifecycleItems([]);
      setTips([]);
    }

    if (FACT_CHECK_ROLES.includes(currentUser.role)) {
      setFactQueue(await getFactCheckQueue());
    } else {
      setFactQueue([]);
    }

    if (LEGAL_REVIEW_ROLES.includes(currentUser.role)) {
      setLegalQueue(await getLegalReviewQueue());
    } else {
      setLegalQueue([]);
    }

    if (currentUser.role === "super_admin") {
      setAuditEvents(await getAuditEvents(30).catch(() => []));
    } else {
      setAuditEvents([]);
    }
  }

  useEffect(() => {
    let active = true;
    refreshAccessToken()
      .then(async (currentUser) => {
        if (!active) return;
        setUser(currentUser);
        setActiveRoles(await getMyRoles());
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
      if (canSetRisk && riskLevel !== "routine") {
        await updateNewsRisk(draft.id, riskLevel, riskRationale);
      }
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
      setRiskLevel("routine");
      setRiskRationale("");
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





  async function recordFactCheck(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!factFormArticleId) return;
    setBusy(true);
    setMessage("");
    try {
      await submitFactCheck(
        factFormArticleId,
        factDecision,
        [{
          claim: factClaim,
          source_title: factSourceTitle,
          source_url: factSourceUrl,
          finding: factFinding,
        }],
        factNote || undefined,
      );
      setMessage("گزارش راستی‌آزمایی برای همین نسخه ثبت شد.");
      setFactFormArticleId(null);
      setFactClaim("");
      setFactSourceTitle("");
      setFactSourceUrl("");
      setFactFinding("");
      setFactNote("");
      setFactDecision("verified");
      await reload();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ثبت راستی‌آزمایی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function recordLegalReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!legalFormArticleId) return;
    setBusy(true);
    setMessage("");
    try {
      await submitLegalReview(
        legalFormArticleId,
        legalDecision,
        [legalArea],
        legalRationale,
      );
      setMessage("تصمیم بازبینی حقوقی برای نسخهٔ جاری ثبت شد.");
      setLegalFormArticleId(null);
      setLegalArea("privacy");
      setLegalRationale("");
      setLegalDecision("cleared");
      await reload();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ثبت بازبینی حقوقی انجام نشد.");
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

  async function submitSourceReview(articleId: string, sourceId: string) {
    if (sourceReviewEvidence.trim().length < 30) {
      setMessage("شرح شواهد بررسی منبع باید حداقل ۳۰ نویسه باشد.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await reviewNewsSource(articleId, sourceId, {
        decision: sourceReviewDecision,
        review_method: sourceReviewMethod,
        evidence_note: sourceReviewEvidence.trim(),
      });
      const detail = await getNewsEditorialDetail(articleId);
      setEditorialDetail(detail);
      setSourceReviewFormId(null);
      setSourceReviewEvidence("");
      setMessage("بررسی مستقل منبع ثبت شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ثبت بررسی مستقل منبع انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function changeSourceLifecycle(articleId: string, sourceId: string) {
    if (sourceLifecycleReason.trim().length < 20) {
      setMessage("دلیل تغییر وضعیت منبع باید حداقل ۲۰ نویسه باشد.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await updateNewsSourceLifecycle(
        articleId,
        sourceId,
        sourceLifecycleStatus,
        sourceLifecycleReason.trim(),
      );
      const detail = await getNewsEditorialDetail(articleId);
      setEditorialDetail(detail);
      setSourceLifecycleFormId(null);
      setSourceLifecycleReason("");
      setMessage("وضعیت چرخهٔ عمر منبع تغییر کرد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تغییر وضعیت منبع انجام نشد.");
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



  async function schedulePublication(articleId: string) {
    if (!scheduleAt) {
      setMessage("زمان انتشار را مشخص کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await scheduleNews(articleId, {
        scheduled_publish_at: new Date(scheduleAt).toISOString(),
        note: "Scheduled by newsroom publisher.",
      });
      setScheduleAt("");
      setMessage("انتشار زمان‌بندی شد؛ scheduler پیش از انتشار gateها را دوباره بررسی می‌کند.");
      await reload();
      await showEditorialDetail(articleId);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "زمان‌بندی انتشار انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function cancelPublicationSchedule(articleId: string) {
    setBusy(true);
    setMessage("");
    try {
      await cancelNewsSchedule(articleId);
      setMessage("برنامهٔ انتشار لغو شد.");
      await reload();
      await showEditorialDetail(articleId);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "لغو برنامه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function takeDownArticle(articleId: string) {
    if (lifecycleReason.trim().length < 20) {
      setMessage("دلیل خارج‌کردن از انتشار باید حداقل ۲۰ نویسه باشد.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await unpublishNews(articleId, lifecycleReason.trim());
      setLifecycleReason("");
      setMessage("خبر از دسترس عمومی خارج شد و رویداد آن در timeline ثبت شد.");
      await reload();
      await showEditorialDetail(articleId);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "خارج‌کردن خبر از انتشار انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function createCorrection(articleId: string) {
    setBusy(true);
    setMessage("");
    try {
      await startNewsCorrection(articleId, {
        title: correctionTitle,
        subtitle: correctionSubtitle || null,
        summary: correctionSummary,
        body: correctionBody,
        correction_note: correctionNote,
      });
      setCorrectionTitle("");
      setCorrectionSubtitle("");
      setCorrectionSummary("");
      setCorrectionBody("");
      setCorrectionNote("");
      setMessage("نسخهٔ اصلاحیه ساخته شد؛ نسخهٔ عمومی قبلی تا عبور نسخهٔ جدید از همهٔ gateها باقی می‌ماند.");
      await reload();
      await showEditorialDetail(articleId);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ساخت اصلاحیه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function retractArticle(articleId: string) {
    if (lifecycleReason.trim().length < 30) {
      setMessage("دلیل ابطال خبر باید حداقل ۳۰ نویسه باشد.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await retractNews(articleId, lifecycleReason.trim());
      setLifecycleReason("");
      setMessage("خبر به‌صورت رسمی ابطال شد و از feed عمومی حذف گردید.");
      await reload();
      await showEditorialDetail(articleId);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ابطال خبر انجام نشد.");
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
  const canSetRisk = canPublish;
  const canFactCheck = FACT_CHECK_ROLES.includes(user.role);
  const canLegalReview = LEGAL_REVIEW_ROLES.includes(user.role);

  if (!canWrite && !canReview && !canFactCheck && !canLegalReview) {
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
          <a className="account-security-link" href="/newsroom/ai">فضای کار عامل‌های هوشمند</a>
          <a className="account-security-link" href="/newsroom/assignments">وظایف و تخصیص‌های تحریریه</a>
          {["reporter", "correspondent", "investigative_journalist", "political_reporter", "economic_reporter", "technology_reporter", "sports_reporter", "international_reporter", "social_reporter", "science_reporter", "culture_reporter"].includes(user.role) && (
            <a className="account-security-link" href="/newsroom/reporter-profile">پروفایل عمومی خبرنگار</a>
          )}
          {["editor_in_chief", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/reporters">مدیریت پروفایل خبرنگاران</a>
          )}
          {["section_editor", "editor_in_chief", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/feedback">صندوق اصلاحیه و شکایت خوانندگان</a>
          )}
          {["section_editor", "editor_in_chief", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/comments">میز نظارت بر دیدگاه‌ها و گزارش‌ها</a>
          )}
          {["reporter", "section_editor", "editor_in_chief", "super_admin", "fact_checker", "legal_reviewer"].includes(user.role) && (
            <a className="account-security-link" href="/newsroom/messages">پیام‌رسان داخلی تحریریه</a>
          )}
          {["section_editor", "editor_in_chief", "legal_reviewer", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/media-rights">کتابخانهٔ رسانه و حقوق انتشار</a>
          )}
          {["editor_in_chief", "super_admin", "legal_reviewer"].includes(user.role) && (
            <a className="account-security-link" href="/admin/ai/reviews">صندوق بازبینی مستقل خروجی‌های AI</a>
          )}
          {["editor_in_chief", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/breaking-news">مدیریت اخبار فوری</a>
          )}
          {["section_editor", "editor_in_chief", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/news-search">جست‌وجوی داخلی و آرشیو تحریریه</a>
          )}
          {["editor_in_chief", "super_admin"].includes(user.role) && (
            <a className="account-security-link" href="/admin/performance">شاخص‌های عملکرد تحریریه و AI</a>
          )}
          {[ "editor_in_chief", "super_admin" ].includes(user.role) && (
            <a className="account-security-link" href="/admin/newsletter-campaigns">مدیریت کمپین‌های خبرنامه</a>
          )}
          <a className="account-security-link" href="/account/notifications">اعلان‌های من</a>
          {(user.role === "super_admin" || user.role === "editor_in_chief") && (
            <>
              <a className="account-security-link" href="/admin/ai">AI Model Control Center</a>
              <a className="account-security-link" href="/admin/rbac">مدیریت نقش‌ها و مجوزها (RBAC)</a>
              {activeRoles.includes("super_admin") && (
                <a className="account-security-link" href="/admin/staff-invitations">دعوت و عضویت کارکنان تحریریه</a>
              )}
              {activeRoles.includes("super_admin") && (
                <a className="account-security-link" href="/admin/operations">پایش workerها و تحویل اعلان‌ها</a>
              )}
              <a className="account-security-link" href="/admin/categories">مدیریت دسته‌بندی‌های خبری</a>
              <a className="account-security-link" href="/admin/homepage">مدیریت صفحهٔ اصلی روزنامه</a>
            </>
          )}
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
              {canSetRisk && (
                <>
                  <label>سطح ریسک
                    <select value={riskLevel} onChange={(event) => setRiskLevel(event.target.value as NewsRiskLevel)}>
                      <option value="routine">عادی</option>
                      <option value="sensitive">حساس — نیازمند بررسی حقوقی</option>
                      <option value="high">پرریسک — نیازمند بررسی حقوقی</option>
                    </select>
                  </label>
                  <label>دلیل ارزیابی ریسک
                    <input minLength={riskLevel === "routine" ? 0 : 10} maxLength={2000} value={riskRationale} onChange={(event) => setRiskRationale(event.target.value)} placeholder="برای خبرهای حساس و پرریسک الزامی است" />
                  </label>
                </>
              )}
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



      {canFactCheck && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Independent verification</span><h2>صف راستی‌آزمایی خبر</h2></div>
            <span className="newsroom-count">{factQueue.length} مورد</span>
          </div>
          {factQueue.length === 0 ? <p className="news-empty">خبر نیازمند راستی‌آزمایی وجود ندارد.</p> : (
            <div className="newsroom-list">
              {factQueue.map((item) => (
                <article className="newsroom-review-item" key={item.id}>
                  <div>
                    <span className={"newsroom-risk risk-" + item.risk_level}>{riskLabel(item.risk_level)}</span>
                    <h3>{item.title}</h3>
                    <p>{item.summary}</p>
                    <small>نسخه {item.current_version_number} · نویسنده: {item.author_user_id}</small>
                  </div>
                  <div className="newsroom-actions">
                    <button disabled={busy} onClick={() => showEditorialDetail(item.id)}>مشاهدهٔ پرونده</button>
                    <button disabled={busy} onClick={() => setFactFormArticleId(factFormArticleId === item.id ? null : item.id)}>ثبت نتیجهٔ بررسی</button>
                  </div>
                  {factFormArticleId === item.id && (
                    <form className="review-evidence-form" onSubmit={recordFactCheck}>
                      <div className="newsroom-form-grid">
                        <label className="full-span">ادعای مورد بررسی
                          <textarea required minLength={8} maxLength={1000} rows={2} value={factClaim} onChange={(event) => setFactClaim(event.target.value)} />
                        </label>
                        <label>عنوان منبع مستقلی که بررسی شد
                          <input required minLength={2} maxLength={250} value={factSourceTitle} onChange={(event) => setFactSourceTitle(event.target.value)} />
                        </label>
                        <label>نشانی شواهد
                          <input required type="url" dir="ltr" value={factSourceUrl} onChange={(event) => setFactSourceUrl(event.target.value)} placeholder="https://example.com/evidence" />
                        </label>
                        <label className="full-span">یافتهٔ راستی‌آزمایی
                          <textarea required minLength={10} maxLength={2000} rows={3} value={factFinding} onChange={(event) => setFactFinding(event.target.value)} />
                        </label>
                        <label>نتیجه
                          <select value={factDecision} onChange={(event) => setFactDecision(event.target.value as FactCheckDecision)}>
                            <option value="verified">تأیید شواهد</option>
                            <option value="revision_required">نیازمند اصلاح</option>
                            <option value="disputed">مورد اختلاف / تأییدنشده</option>
                          </select>
                        </label>
                        <label>یادداشت تکمیلی
                          <input maxLength={10000} value={factNote} onChange={(event) => setFactNote(event.target.value)} />
                        </label>
                      </div>
                      <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال ثبت..." : "ثبت راستی‌آزمایی نسخهٔ جاری"}</button>
                    </form>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {canLegalReview && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Legal clearance</span><h2>صف بازبینی حقوقی</h2></div>
            <span className="newsroom-count">{legalQueue.length} پرونده</span>
          </div>
          {legalQueue.length === 0 ? <p className="news-empty">خبر حساس یا پرریسک آمادهٔ بررسی حقوقی نیست.</p> : (
            <div className="newsroom-list">
              {legalQueue.map((item) => (
                <article className="newsroom-review-item" key={item.id}>
                  <div>
                    <span className={"newsroom-risk risk-" + item.risk_level}>{riskLabel(item.risk_level)}</span>
                    <h3>{item.title}</h3>
                    <p>{item.summary}</p>
                    <small>نسخه {item.current_version_number} · ارزیابی ریسک: {item.risk_assessment_note || "بدون یادداشت"}</small>
                  </div>
                  <div className="newsroom-actions">
                    <button disabled={busy} onClick={() => showEditorialDetail(item.id)}>پرونده و شواهد</button>
                    <button disabled={busy} onClick={() => setLegalFormArticleId(legalFormArticleId === item.id ? null : item.id)}>ثبت نظر حقوقی</button>
                  </div>
                  {legalFormArticleId === item.id && (
                    <form className="review-evidence-form" onSubmit={recordLegalReview}>
                      <div className="newsroom-form-grid">
                        <label>حوزهٔ بررسی
                          <select value={legalArea} onChange={(event) => setLegalArea(event.target.value)}>
                            <option value="defamation">افترا و ادعاهای آسیب‌زننده</option>
                            <option value="privacy">حریم خصوصی</option>
                            <option value="copyright">حق نشر و مالکیت فکری</option>
                            <option value="court_order">دستور قضایی / محدودیت انتشار</option>
                            <option value="election_sensitivity">حساسیت انتخاباتی</option>
                            <option value="minors">اطلاعات مربوط به افراد زیر سن قانونی</option>
                            <option value="national_security">امنیت ملی و ریسک عمومی</option>
                            <option value="other">سایر</option>
                          </select>
                        </label>
                        <label>نتیجه
                          <select value={legalDecision} onChange={(event) => setLegalDecision(event.target.value as LegalReviewDecision)}>
                            <option value="cleared">مجاز برای انتشار</option>
                            <option value="revision_required">نیازمند اصلاح حقوقی</option>
                            <option value="hold">توقف انتشار</option>
                          </select>
                        </label>
                        <label className="full-span">استدلال و دامنهٔ بررسی
                          <textarea required minLength={20} maxLength={10000} rows={4} value={legalRationale} onChange={(event) => setLegalRationale(event.target.value)} />
                        </label>
                      </div>
                      <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال ثبت..." : "ثبت تصمیم حقوقی نسخهٔ جاری"}</button>
                    </form>
                  )}
                </article>
              ))}
            </div>
          )}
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
            <div className="editorial-source-governance-list">
              {editorialDetail.sources.map((source) => {
                const reviews = editorialDetail.source_reviews.filter((review) => review.source_id === source.id);
                return (
                  <article className="editorial-source-governance-card" key={source.id}>
                    <div className="editorial-source-heading">
                      <div>
                        {source.url ? (
                          <a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a>
                        ) : (
                          <strong>{source.title}</strong>
                        )}
                        <small>{source.source_type} · نسخه {source.version_number}</small>
                      </div>
                      <div className="editorial-source-badges">
                        <span className={"source-lifecycle-badge source-" + source.lifecycle_status}>{statusLabel(source.lifecycle_status)}</span>
                        <span>{source.confidentiality_level === "public" ? "عمومی" : source.confidentiality_level === "anonymous" ? "ناشناس" : "محرمانه"}</span>
                        {source.is_redacted && <span>جزئیات محدودشده</span>}
                      </div>
                    </div>
                    {source.note && <p>{source.note}</p>}
                    {source.latest_review_decision && (
                      <p className="source-review-summary">
                        آخرین بررسی: {statusLabel(source.latest_review_decision)} · {reviews.length} سابقه
                      </p>
                    )}
                    {reviews.length > 0 && (
                      <div className="source-review-history">
                        {reviews.map((review) => (
                          <article key={review.id}>
                            <strong>{statusLabel(review.decision)} · {review.review_method}</strong>
                            <small>{review.reviewer_user_id ? "بازبین: " + review.reviewer_user_id + " · " : ""}{new Date(review.created_at).toLocaleString("fa-IR")}</small>
                            {review.evidence_note && <p>{review.evidence_note}</p>}
                            {review.evidence_digest && <code>SHA-256: {review.evidence_digest}</code>}
                          </article>
                        ))}
                      </div>
                    )}
                    {user && FACT_CHECK_ROLES.includes(user.role) && !source.is_redacted &&
                      source.version_number === editorialDetail.article.current_version_number &&
                      ["draft", "submitted", "revision_required", "rejected", "correction_draft", "correction_submitted", "correction_revision_required"].includes(editorialDetail.article.status) && (
                        <div className="source-governance-actions">
                          {sourceReviewFormId === source.id ? (
                            <form className="source-governance-form" onSubmit={(event) => { event.preventDefault(); void submitSourceReview(editorialDetail.article.id, source.id); }}>
                              <h4>ثبت بررسی مستقل منبع</h4>
                              <div className="source-governance-form-grid">
                                <label>نتیجهٔ بررسی
                                  <select value={sourceReviewDecision} onChange={(event) => setSourceReviewDecision(event.target.value as typeof sourceReviewDecision)}>
                                    <option value="verified">تأیید بر پایهٔ شواهد</option>
                                    <option value="disputed">مورد اختلاف</option>
                                    <option value="needs_more_evidence">نیازمند شواهد بیشتر</option>
                                    <option value="unavailable">منبع در دسترس نیست</option>
                                  </select>
                                </label>
                                <label>روش بررسی
                                  <select value={sourceReviewMethod} onChange={(event) => setSourceReviewMethod(event.target.value as typeof sourceReviewMethod)}>
                                    <option value="primary_document">بررسی سند اولیه</option>
                                    <option value="official_record">رکورد رسمی</option>
                                    <option value="direct_contact">تماس مستقیم</option>
                                    <option value="cross_source_corroboration">تطبیق با منابع مستقل</option>
                                    <option value="archived_copy">نسخهٔ آرشیوشده</option>
                                    <option value="other">روش دیگر</option>
                                  </select>
                                </label>
                              </div>
                              <label>شرح شواهد و روش بررسی
                                <textarea minLength={30} maxLength={10000} required rows={3} value={sourceReviewEvidence} onChange={(event) => setSourceReviewEvidence(event.target.value)} />
                              </label>
                              <div className="source-governance-button-row">
                                <button type="submit" className="newsroom-primary-button" disabled={busy}>ثبت بررسی</button>
                                <button type="button" disabled={busy} onClick={() => setSourceReviewFormId(null)}>انصراف</button>
                              </div>
                            </form>
                          ) : (
                            <button type="button" disabled={busy} onClick={() => setSourceReviewFormId(source.id)}>ثبت بررسی مستقل</button>
                          )}
                        </div>
                      )}
                    {user && EDITOR_ROLES.includes(user.role) && (
                      <div className="source-governance-actions">
                        {sourceLifecycleFormId === source.id ? (
                          <form className="source-governance-form" onSubmit={(event) => { event.preventDefault(); void changeSourceLifecycle(editorialDetail.article.id, source.id); }}>
                            <h4>تغییر وضعیت منبع</h4>
                            <label>وضعیت جدید
                              <select value={sourceLifecycleStatus} onChange={(event) => setSourceLifecycleStatus(event.target.value as typeof sourceLifecycleStatus)}>
                                <option value="active">فعال</option>
                                <option value="disputed">مورد اختلاف</option>
                                <option value="unavailable">غیرقابل دسترس</option>
                                <option value="archived">آرشیوشده</option>
                                <option value="superseded">جایگزین‌شده</option>
                              </select>
                            </label>
                            <label>دلیل تغییر
                              <textarea minLength={20} maxLength={3000} required rows={2} value={sourceLifecycleReason} onChange={(event) => setSourceLifecycleReason(event.target.value)} />
                            </label>
                            <div className="source-governance-button-row">
                              <button type="submit" disabled={busy}>ثبت وضعیت</button>
                              <button type="button" disabled={busy} onClick={() => setSourceLifecycleFormId(null)}>انصراف</button>
                            </div>
                          </form>
                        ) : (
                          <button type="button" disabled={busy} onClick={() => setSourceLifecycleFormId(source.id)}>مدیریت وضعیت منبع</button>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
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

          <div className="editorial-detail-subheading">تاریخچهٔ راستی‌آزمایی</div>
          {editorialDetail.fact_checks.length === 0 ? (
            <p className="news-empty">برای نسخه‌های این خبر راستی‌آزمایی ثبت نشده است.</p>
          ) : (
            <div className="editorial-review-history">
              {editorialDetail.fact_checks.map((record) => (
                <article key={record.id}>
                  <strong>نسخه {record.version_number} · {statusLabel(record.decision)}</strong>
                  <small>بازبین: {record.reviewer_user_id} · {new Date(record.created_at).toLocaleString("fa-IR")}</small>
                  {record.note && <p>{record.note}</p>}
                  {record.evidence_items.map((evidence, index) => (
                    <div className="editorial-evidence-item" key={index}>
                      <strong>{evidence.claim}</strong>
                      <a href={evidence.source_url} target="_blank" rel="noopener noreferrer">{evidence.source_title}</a>
                      <p>{evidence.finding}</p>
                    </div>
                  ))}
                </article>
              ))}
            </div>
          )}
          <div className="editorial-detail-subheading">بازبینی حقوقی</div>
          {editorialDetail.legal_reviews.length === 0 ? (
            <p className="news-empty">تصمیم حقوقی برای نسخه‌های این خبر ثبت نشده است.</p>
          ) : (
            <div className="editorial-review-history">
              {editorialDetail.legal_reviews.map((record) => (
                <article key={record.id}>
                  <strong>نسخه {record.version_number} · {statusLabel(record.decision)}</strong>
                  <small>بازبین: {record.reviewer_user_id} · حوزه‌ها: {record.areas_reviewed.join("، ")}</small>
                  <p>{record.rationale}</p>
                </article>
              ))}
            </div>
          )}


          <div className="editorial-detail-subheading">مدیریت چرخهٔ عمر انتشار</div>
          <div className="newsroom-lifecycle-controls">
            <p className="tip-privacy-note">انتشار زمان‌بندی‌شده فقط پس از تأیید نسخهٔ جاری ثبت می‌شود؛ scheduler هنگام اجرا همهٔ review gateها را دوباره کنترل می‌کند.</p>
            {editorialDetail.article.status === "approved" && editorialDetail.article.published_version_number === null && canPublish && (
              <form className="lifecycle-action-form" onSubmit={(event) => { event.preventDefault(); void schedulePublication(editorialDetail.article.id); }}>
                <label>زمان انتشار (به وقت محلی دستگاه)
                  <input type="datetime-local" required value={scheduleAt} onChange={(event) => setScheduleAt(event.target.value)} />
                </label>
                <button className="newsroom-primary-button" type="submit" disabled={busy}>زمان‌بندی انتشار</button>
              </form>
            )}
            {editorialDetail.article.status === "scheduled" && canPublish && (
              <div className="lifecycle-action-row">
                <span>زمان برنامه‌ریزی‌شده: {editorialDetail.article.scheduled_publish_at ? new Date(editorialDetail.article.scheduled_publish_at).toLocaleString("fa-IR") : "نامشخص"}</span>
                <button type="button" disabled={busy} onClick={() => void cancelPublicationSchedule(editorialDetail.article.id)}>لغو زمان‌بندی</button>
              </div>
            )}
            {editorialDetail.article.status === "published" && canPublish && (
              <>
                <form className="lifecycle-action-form" onSubmit={(event) => { event.preventDefault(); void takeDownArticle(editorialDetail.article.id); }}>
                  <label>دلیل خارج‌کردن از انتشار
                    <textarea minLength={20} maxLength={2000} required rows={2} value={lifecycleReason} onChange={(event) => setLifecycleReason(event.target.value)} />
                  </label>
                  <button type="submit" disabled={busy}>خارج‌کردن موقت از انتشار</button>
                </form>
                <form className="lifecycle-action-form" onSubmit={(event) => { event.preventDefault(); void createCorrection(editorialDetail.article.id); }}>
                  <h3>ایجاد نسخهٔ اصلاحیه</h3>
                  <p className="tip-privacy-note">نسخهٔ عمومی قبلی تا زمانی که نسخهٔ اصلاحی منبع، fact-check، legal review لازم و تأیید مستقل نگیرد، بدون تغییر باقی می‌ماند.</p>
                  <label>عنوان اصلاح‌شده<input required minLength={8} maxLength={300} value={correctionTitle} onChange={(event) => setCorrectionTitle(event.target.value)} /></label>
                  <label>زیرعنوان<input maxLength={500} value={correctionSubtitle} onChange={(event) => setCorrectionSubtitle(event.target.value)} /></label>
                  <label>خلاصهٔ اصلاح‌شده<textarea required minLength={20} maxLength={3000} rows={3} value={correctionSummary} onChange={(event) => setCorrectionSummary(event.target.value)} /></label>
                  <label>متن اصلاح‌شده<textarea required minLength={50} maxLength={100000} rows={8} value={correctionBody} onChange={(event) => setCorrectionBody(event.target.value)} /></label>
                  <label>شرح دقیق اصلاحیه<textarea required minLength={20} maxLength={2000} rows={3} value={correctionNote} onChange={(event) => setCorrectionNote(event.target.value)} /></label>
                  <button className="newsroom-primary-button" type="submit" disabled={busy}>ایجاد نسخهٔ اصلاحیه</button>
                </form>
                <form className="lifecycle-action-form" onSubmit={(event) => { event.preventDefault(); void retractArticle(editorialDetail.article.id); }}>
                  <label>دلیل رسمی ابطال<textarea minLength={30} maxLength={5000} required rows={3} value={lifecycleReason} onChange={(event) => setLifecycleReason(event.target.value)} /></label>
                  <button className="session-revoke-all" type="submit" disabled={busy}>ابطال رسمی خبر و حذف از feed عمومی</button>
                </form>
              </>
            )}
          </div>
          <div className="editorial-detail-subheading">Timeline تغییرات انتشار</div>
          {editorialDetail.lifecycle_events.length === 0 ? (
            <p className="news-empty">رویداد چرخهٔ عمر ثبت نشده است.</p>
          ) : (
            <div className="editorial-review-history">
              {editorialDetail.lifecycle_events.map((event) => (
                <article key={event.id}>
                  <strong>{event.event_type} · {event.version_number === null ? "بدون نسخه" : "نسخه " + event.version_number}</strong>
                  <small>{event.actor_type === "system" ? "سامانه" : event.actor_user_id || "کاربر"} · {new Date(event.created_at).toLocaleString("fa-IR")}</small>
                  {event.scheduled_for && <small>زمان برنامه‌ریزی‌شده: {new Date(event.scheduled_for).toLocaleString("fa-IR")}</small>}
                  {event.note && <p>{event.note}</p>}
                </article>
              ))}
            </div>
          )}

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



      {canReview && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Publication lifecycle</span><h2>مدیریت خبرهای منتشرشده و اصلاحیه‌ها</h2></div>
            <span className="newsroom-count">{lifecycleItems.length} پرونده</span>
          </div>
          {lifecycleItems.length === 0 ? <p className="news-empty">خبر زمان‌بندی‌شده، منتشرشده یا نیازمند پیگیری lifecycle وجود ندارد.</p> : (
            <div className="newsroom-list">
              {lifecycleItems.map((item) => (
                <article className="newsroom-review-item" key={item.id}>
                  <div>
                    <span className={"newsroom-status status-" + item.status}>{statusLabel(item.status)}</span>
                    <h3>{item.title}</h3>
                    <p>{item.summary}</p>
                    <small>
                      نسخهٔ جاری {item.current_version_number}
                      {item.published_version_number === null ? "" : " · نسخهٔ عمومی " + item.published_version_number}
                      {item.scheduled_publish_at ? " · " + new Date(item.scheduled_publish_at).toLocaleString("fa-IR") : ""}
                    </small>
                  </div>
                  <button type="button" disabled={busy} onClick={() => showEditorialDetail(item.id)}>پرونده و timeline</button>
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
                  <div className="newsroom-actions">
                    <button type="button" disabled={busy} onClick={() => showEditorialDetail(item.id)}>پرونده و زمان‌بندی</button>
                    <button className="newsroom-primary-button" disabled={busy} onClick={() => publish(item.id)}>انتشار فوری</button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
