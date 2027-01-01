"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  ApiUser,
  completeMfaLogin,
  login,
  logout,
  refreshAccessToken,
  register,
  resendVerification,
} from "@/lib/api";

type Mode = "login" | "register";

export function AuthForm() {
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [user, setUser] = useState<ApiUser | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [needsVerification, setNeedsVerification] = useState(false);
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");

  useEffect(() => {
    let mounted = true;
    refreshAccessToken()
      .then((currentUser) => {
        if (mounted) setUser(currentUser);
      })
      .catch(() => {
        // A missing refresh session is expected for signed-out visitors.
      });
    return () => {
      mounted = false;
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setNeedsVerification(false);
    try {
      if (mfaChallengeToken) {
        const currentUser = await completeMfaLogin(mfaChallengeToken, mfaCode.trim());
        setUser(currentUser);
        setMfaChallengeToken(null);
        setMfaCode("");
        setPassword("");
        setMessage("ورود دومرحله‌ای موفق بود.");
        return;
      }

      if (mode === "register") {
        await register(email, password);
      }
      const result = await login(email, password);
      if ("challenge_token" in result) {
        setMfaChallengeToken(result.challenge_token);
        setPassword("");
        setMessage("گذرواژه تأیید شد. کد شش‌رقمی برنامهٔ Authenticator یا کد بازیابی را وارد کنید.");
        return;
      }
      setUser(result.user);
      setPassword("");
      setMessage(mode === "register" ? "حساب کاربری ساخته شد و وارد شدید." : "ورود موفق بود.");
    } catch (error) {
      if (error instanceof ApiError && error.status === 403 && error.message.toLowerCase().includes("email verification")) {
        setNeedsVerification(true);
        setMessage("برای ورود ابتدا باید نشانی ایمیل خود را تأیید کنید.");
      } else {
        setMessage(error instanceof ApiError ? error.message : "ارتباط با سرور برقرار نشد.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function resendVerificationEmail() {
    setBusy(true);
    setMessage("");
    try {
      const result = await resendVerification(email);
      setMessage(result.message);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ارسال ایمیل تأیید انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setMessage("");
    try {
      await logout();
      setUser(null);
      setMessage("از حساب کاربری خارج شدید.");
    } catch {
      setMessage("خروج کامل نشد. اتصال سرور را بررسی کنید.");
    } finally {
      setBusy(false);
    }
  }

  if (user) {
    return (
      <section className="auth-panel" aria-live="polite">
        <span className="eyebrow">حساب کاربری</span>
        <h1>خوش آمدید</h1>
        <p className="auth-description">{user.email}</p>
        <div className="auth-user-meta">
          <span>شناسه نقش</span>
          <strong>{user.role}</strong>
        </div>
        <a className="account-security-link" href="/account/security">مدیریت امنیت حساب و نشست‌ها</a>
        <a className="account-security-link" href="/account/mfa">تنظیم تأیید هویت دومرحله‌ای (MFA)</a>
        <button className="auth-submit" onClick={signOut} disabled={busy}>
          {busy ? "در حال انجام..." : "خروج امن"}
        </button>
        {message && <p className="auth-message" role="status">{message}</p>}
      {needsVerification && (
        <button className="auth-secondary-action" type="button" onClick={resendVerificationEmail} disabled={busy || !email}>
          ارسال مجدد ایمیل تأیید
        </button>
      )}
      {mode === "login" && <a className="account-security-link" href="/forgot-password">گذرواژه را فراموش کرده‌اید؟</a>}
      </section>
    );
  }

  return (
    <section className="auth-panel">
      <a className="auth-back" href="/">← بازگشت به روزنامه</a>
      <span className="eyebrow">دسترسی خوانندگان</span>
      <h1>{mode === "login" ? "ورود به دیدبان" : "ساخت حساب خواننده"}</h1>
      <p className="auth-description">
        ورود کارکنان تحریریه و اعطای نقش‌های مدیریتی از مسیر دعوت‌نامه و مجوزهای سازمانی انجام خواهد شد.
      </p>

      <div className="auth-switch" role="group" aria-label="نوع عملیات">
        <button type="button" className={mode === "login" ? "selected" : ""} onClick={() => setMode("login")}>
          ورود
        </button>
        <button type="button" className={mode === "register" ? "selected" : ""} onClick={() => setMode("register")}>
          عضویت
        </button>
      </div>

      <form onSubmit={submit}>
        {mfaChallengeToken ? (
          <>
            <label htmlFor="auth-mfa-code">کد دومرحله‌ای یا کد بازیابی</label>
            <input
              id="auth-mfa-code"
              type="text"
              inputMode="text"
              autoComplete="one-time-code"
              required
              minLength={6}
              maxLength={32}
              dir="ltr"
              value={mfaCode}
              onChange={(event) => setMfaCode(event.target.value)}
              placeholder="000000"
            />
            <button className="auth-submit" type="submit" disabled={busy}>
              {busy ? "در حال تأیید..." : "تکمیل ورود دومرحله‌ای"}
            </button>
            <button
              className="auth-secondary-action"
              type="button"
              disabled={busy}
              onClick={() => { setMfaChallengeToken(null); setMfaCode(""); setMessage("برای شروع دوباره، گذرواژه را وارد کنید."); }}
            >
              بازگشت به ورود با گذرواژه
            </button>
          </>
        ) : (
          <>
            <label htmlFor="auth-email">ایمیل</label>
            <input
              id="auth-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@example.com"
            />
            <label htmlFor="auth-password">گذرواژه</label>
            <input
              id="auth-password"
              type="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              minLength={mode === "register" ? 12 : 1}
              maxLength={128}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder={mode === "register" ? "حداقل ۱۲ نویسه" : "گذرواژه"}
            />
            <button className="auth-submit" type="submit" disabled={busy}>
              {busy ? "در حال بررسی..." : mode === "login" ? "ورود امن" : "ایجاد حساب"}
            </button>
          </>
        )}
      </form>
      {message && <p className="auth-message" role="status">{message}</p>}
      {needsVerification && (
        <button
          className="auth-secondary-action"
          type="button"
          onClick={resendVerificationEmail}
          disabled={busy || !email.trim()}
        >
          {busy ? "در حال ارسال..." : "ارسال مجدد ایمیل تأیید"}
        </button>
      )}
      <p className="auth-footnote">
        نشست تمدید با کوکی HttpOnly انجام می‌شود و access token در حافظهٔ صفحه نگهداری می‌شود.
      </p>
    </section>
  );
}
