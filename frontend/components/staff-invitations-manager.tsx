"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  StaffInvitationCreatePayload,
  StaffInvitationDto,
  createStaffInvitation,
  getMyRoles,
  getStaffInvitations,
  refreshAccessToken,
  revokeStaffInvitation,
} from "@/lib/api";

const ROLE_OPTIONS: Array<{ value: StaffInvitationCreatePayload["role_slug"]; label: string }> = [
  { value: "reporter", label: "خبرنگار" },
  { value: "section_editor", label: "دبیر سرویس" },
  { value: "fact_checker", label: "راستی‌آزما" },
  { value: "legal_reviewer", label: "بازبین حقوقی" },
  { value: "editor_in_chief", label: "سردبیر ارشد" },
];

const DELIVERY_LABELS: Record<StaffInvitationDto["delivery_status"], string> = {
  sending: "در حال ارسال",
  sent: "ارسال موفق",
  failed: "ارسال ناموفق",
  unknown: "نتیجهٔ ارسال نامشخص",
};

function fmtDate(value: string | null): string {
  return value ? new Date(value).toLocaleString("fa-IR") : "—";
}

function isPending(invitation: StaffInvitationDto): boolean {
  return !invitation.accepted_at && !invitation.revoked_at
    && new Date(invitation.expires_at).getTime() > Date.now();
}

export function StaffInvitationsManager() {
  const [authorized, setAuthorized] = useState(false);
  const [invitations, setInvitations] = useState<StaffInvitationDto[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<StaffInvitationCreatePayload["role_slug"]>("reporter");
  const [expiresInDays, setExpiresInDays] = useState(7);
  const [revokeId, setRevokeId] = useState<string | null>(null);
  const [revokeReason, setRevokeReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const pendingCount = useMemo(
    () => invitations.filter(isPending).length,
    [invitations],
  );

  async function load() {
    await refreshAccessToken();
    const rows = await getStaffInvitations();
    setInvitations(rows);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await refreshAccessToken();
        const roles = await getMyRoles();
        if (!roles.includes("super_admin")) {
          if (active) setError("این صفحه فقط برای مدیرکل مجاز است.");
          return;
        }
        const rows = await getStaffInvitations();
        if (active) {
          setInvitations(rows);
          setAuthorized(true);
        }
      } catch (reason) {
        if (active) setError(reason instanceof ApiError
          ? reason.message
          : "دریافت فهرست دعوت‌ها انجام نشد.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, []);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail) {
      setError("ایمیل کارکنان را وارد کنید.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const created = await createStaffInvitation({
        email: normalizedEmail,
        role_slug: role,
        expires_in_days: expiresInDays,
      });
      setEmail("");
      await load();
      setMessage(
        created.delivery_status === "sent"
          ? "دعوت‌نامه با موفقیت ارسال شد. توکن خام فقط در ایمیل وجود دارد و در این پنل نمایش داده نمی‌شود."
          : created.delivery_status === "unknown"
            ? "نتیجهٔ تحویل ایمیل نامشخص است. برای جلوگیری از ارسال تکراری، سامانه آن را دوباره ارسال نمی‌کند؛ دعوت را لغو کنید و پس از بررسی SMTP دعوت تازه بسازید."
            : "دعوت ثبت شد، اما ایمیل ارسال نشد. تنظیمات SMTP را بررسی و در صورت نیاز دعوت تازه ایجاد کنید.",
      );
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ایجاد دعوت‌نامه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(invitation: StaffInvitationDto) {
    if (revokeReason.trim().length < 10) {
      setError("برای لغو دعوت‌نامه دلیل حداقل ۱۰ نویسه‌ای لازم است.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await revokeStaffInvitation(invitation.id, revokeReason.trim());
      setRevokeId(null);
      setRevokeReason("");
      await load();
      setMessage("دعوت‌نامه لغو شد؛ لینک قبلی دیگر قابل استفاده نیست.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "لغو دعوت‌نامه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری دعوت‌های کارکنان...</p></main>;
  }

  if (!authorized) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <section className="newsroom-empty">
          <h1>دسترسی مدیرکل لازم است</h1>
          <p>{error || "مدیریت دعوت کارکنان فقط برای super_admin مجاز است."}</p>
          <a className="newsroom-primary-link" href="/login">ورود</a>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell staff-invitations-manager">
      <header className="ai-control-header">
        <div className="admin-quick-links">
          <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
          <a className="newsroom-primary-link" href="/admin/rbac">مدیریت انتساب‌های RBAC</a>
        </div>
        <span className="eyebrow">Identity lifecycle · Staff onboarding</span>
        <h1>دعوت و عضویت کارکنان تحریریه</h1>
        <p>دعوت‌نامه‌های یک‌بارمصرف و زمان‌دار برای نقش‌های تحریریه. ثبت‌نام عمومی همچنان فقط نقش خواننده می‌گیرد.</p>
        <div className="ai-safety-banner">
          <strong>اصل امنیت دعوت</strong>
          <span>توکن خام در دیتابیس یا پاسخ API ذخیره/نمایش داده نمی‌شود؛ فقط digest آن نگهداری می‌شود. نقش super_admin از دعوت ایمیلی قابل اعطا نیست. حساب‌های موجود باید از مسیر RBAC مدیریت شوند.</span>
        </div>
      </header>

      {error && <p className="newsroom-message" role="alert">{error}</p>}
      {message && <p className="newsroom-message" role="status">{message}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Create invitation</span><h2>صدور دعوت‌نامه</h2></div>
          <span className="newsroom-count">{pendingCount} دعوت فعال</span>
        </div>
        <form className="staff-invite-form" onSubmit={create}>
          <label>ایمیل سازمانی/کارکنان
            <input
              type="email"
              autoComplete="email"
              required
              maxLength={320}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="journalist@example.org"
              disabled={busy}
            />
          </label>
          <label>نقش مورد دعوت
            <select value={role} onChange={(event) => setRole(event.target.value as StaffInvitationCreatePayload["role_slug"])} disabled={busy}>
              {ROLE_OPTIONS.map((item) => <option value={item.value} key={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label>اعتبار دعوت‌نامه
            <select value={expiresInDays} onChange={(event) => setExpiresInDays(Number(event.target.value))} disabled={busy}>
              <option value={1}>۱ روز</option>
              <option value={3}>۳ روز</option>
              <option value={7}>۷ روز</option>
              <option value={14}>۱۴ روز</option>
              <option value={30}>۳۰ روز</option>
            </select>
          </label>
          <button type="submit" className="newsroom-primary-button" disabled={busy || !email.trim()}>
            {busy ? "در حال ثبت..." : "ارسال دعوت‌نامه"}
          </button>
        </form>
        <p className="tip-privacy-note">اگر ارسال SMTP نامشخص باشد، سامانه ارسال خودکار مجدد انجام نمی‌دهد. برای جلوگیری از دو دعوت فعال، دعوت جدید به‌صورت اتمیک دعوت فعال قبلی همان ایمیل را جایگزین و لغو می‌کند.</p>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Invitation ledger</span><h2>تاریخچهٔ دعوت‌ها</h2></div>
          <button type="button" disabled={busy} onClick={async () => {
            setBusy(true);
            setError("");
            try { await load(); setMessage("فهرست دعوت‌ها تازه‌سازی شد."); }
            catch (reason) { setError(reason instanceof ApiError ? reason.message : "تازه‌سازی انجام نشد."); }
            finally { setBusy(false); }
          }}>تازه‌سازی</button>
        </div>

        {invitations.length === 0 ? (
          <p className="news-empty">هنوز دعوت‌نامه‌ای ثبت نشده است.</p>
        ) : (
          <div className="staff-invite-list">
            {invitations.map((invitation) => (
              <article className="staff-invite-card" key={invitation.id}>
                <div className="staff-invite-card-heading">
                  <div>
                    <strong dir="ltr">{invitation.email}</strong>
                    <small>{ROLE_OPTIONS.find((item) => item.value === invitation.role_slug)?.label ?? invitation.role_slug}</small>
                  </div>
                  <span className={"staff-invite-delivery status-" + invitation.delivery_status}>
                    {DELIVERY_LABELS[invitation.delivery_status]}
                  </span>
                </div>
                <div className="staff-invite-dates">
                  <span>ایجاد: {fmtDate(invitation.created_at)}</span>
                  <span>انقضا: {fmtDate(invitation.expires_at)}</span>
                  {invitation.accepted_at && <span>پذیرش: {fmtDate(invitation.accepted_at)}</span>}
                  {invitation.revoked_at && <span>لغو: {fmtDate(invitation.revoked_at)}</span>}
                </div>
                {invitation.revoke_reason && <p>دلیل لغو: {invitation.revoke_reason}</p>}

                {isPending(invitation) && (
                  <div className="staff-invite-revoke">
                    {revokeId === invitation.id ? (
                      <form onSubmit={(event) => { event.preventDefault(); void revoke(invitation); }}>
                        <label>دلیل لغو دعوت
                          <textarea rows={2} maxLength={1200} value={revokeReason} onChange={(event) => setRevokeReason(event.target.value)} />
                        </label>
                        <div>
                          <button type="submit" disabled={busy || revokeReason.trim().length < 10}>تأیید لغو</button>
                          <button type="button" disabled={busy} onClick={() => { setRevokeId(null); setRevokeReason(""); }}>انصراف</button>
                        </div>
                      </form>
                    ) : (
                      <button type="button" disabled={busy} onClick={() => { setRevokeId(invitation.id); setRevokeReason(""); }}>
                        لغو دعوت‌نامه
                      </button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
