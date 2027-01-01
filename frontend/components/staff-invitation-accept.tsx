"use client";

import { FormEvent, useState } from "react";
import { ApiError, acceptStaffInvitation } from "@/lib/api";

export function StaffInvitationAccept({ token }: { token: string }) {
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [acceptedEmail, setAcceptedEmail] = useState("");
  const [acceptedRole, setAcceptedRole] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!token || token.length < 32) {
      setError("لینک دعوت معتبر نیست یا ناقص است.");
      return;
    }
    if (password.length < 12 || password.length > 128) {
      setError("گذرواژه باید بین ۱۲ تا ۱۲۸ نویسه باشد.");
      return;
    }
    if (password !== confirmPassword) {
      setError("تکرار گذرواژه با گذرواژه یکسان نیست.");
      return;
    }

    setBusy(true);
    try {
      const account = await acceptStaffInvitation(token, password);
      setAcceptedEmail(account.email);
      setAcceptedRole(account.role);
      setPassword("");
      setConfirmPassword("");
    } catch (reason) {
      setError(reason instanceof ApiError
        ? reason.message
        : "پذیرش دعوت انجام نشد. ممکن است لینک منقضی، لغو یا قبلاً استفاده شده باشد.");
    } finally {
      setBusy(false);
    }
  }

  if (acceptedEmail) {
    return (
      <main className="auth-page staff-invitation-page">
        <section className="auth-panel staff-invitation-panel" aria-live="polite">
          <span className="eyebrow">Newsroom identity</span>
          <h1>عضویت تحریریه فعال شد</h1>
          <p>حساب شما با موفقیت ایجاد شد و نقش سازمانی از دعوت معتبر ثبت شد.</p>
          <div className="staff-invite-success-detail">
            <strong dir="ltr">{acceptedEmail}</strong>
            <span>نقش: {acceptedRole}</span>
          </div>
          <p>برای دریافت نشست ورود، اکنون با ایمیل و گذرواژه‌ای که تعیین کردید وارد شوید.</p>
          <a className="auth-submit staff-invite-login-link" href="/login">ورود به حساب</a>
        </section>
      </main>
    );
  }

  if (!token || token.length < 32) {
    return (
      <main className="auth-page staff-invitation-page">
        <section className="auth-panel staff-invitation-panel">
          <a className="auth-back" href="/">← بازگشت به روزنامه</a>
          <span className="eyebrow">Secure staff onboarding</span>
          <h1>لینک دعوت معتبر نیست</h1>
          <p>لینک دعوت در نشانی صفحه وجود ندارد یا ناقص است. از مدیرکل بخواهید دعوت تازه‌ای صادر کند.</p>
        </section>
      </main>
    );
  }

  return (
    <main className="auth-page staff-invitation-page">
      <section className="auth-panel staff-invitation-panel">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Secure staff onboarding</span>
        <h1>پذیرش دعوت‌نامهٔ تحریریه</h1>
        <p>برای فعال‌کردن حساب کارکنان، گذرواژهٔ جدید تعیین کنید. لینک دعوت یک‌بارمصرف است و پس از پذیرش دیگر قابل استفاده نیست.</p>
        <div className="staff-invite-security-note">
          <strong>نکتهٔ امنیتی</strong>
          <span>پذیرش دعوت، حساب و نقش سازمانی را ایجاد می‌کند؛ برای دریافت نشست ورود باید پس از آن به‌صورت عادی وارد شوید.</span>
        </div>
        <form className="staff-invite-accept-form" onSubmit={submit}>
          <label htmlFor="staff-invite-password">گذرواژهٔ جدید</label>
          <input
            id="staff-invite-password"
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={128}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            disabled={busy}
          />
          <label htmlFor="staff-invite-confirm">تکرار گذرواژه</label>
          <input
            id="staff-invite-confirm"
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={128}
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            disabled={busy}
          />
          {error && <p className="auth-message staff-invite-error" role="alert">{error}</p>}
          <button type="submit" className="auth-submit" disabled={busy || password.length < 12 || confirmPassword.length < 12}>
            {busy ? "در حال پذیرش دعوت..." : "تأیید و ایجاد حساب"}
          </button>
        </form>
      </section>
    </main>
  );
}
