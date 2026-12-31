"use client";

import { FormEvent, useState } from "react";
import { ApiError, requestPasswordReset } from "@/lib/api";

export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await requestPasswordReset(email);
      setMessage(result.message);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "درخواست بازیابی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="identity-flow-shell">
      <section className="auth-panel">
        <a className="auth-back" href="/login">← بازگشت به ورود</a>
        <span className="eyebrow">Password recovery</span>
        <h1>بازیابی گذرواژه</h1>
        <p className="auth-description">
          نشانی ایمیل حساب را وارد کنید. برای حفظ حریم خصوصی، پاسخ سامانه وجود یا نبود حساب را مشخص نمی‌کند.
        </p>
        <form onSubmit={submit}>
          <label htmlFor="forgot-email">ایمیل</label>
          <input
            id="forgot-email"
            type="email"
            autoComplete="email"
            required
            dir="ltr"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <button className="auth-submit" type="submit" disabled={busy}>
            {busy ? "در حال ارسال..." : "ارسال دستورالعمل بازیابی"}
          </button>
        </form>
        {message && <p className="auth-message" role="status">{message}</p>}
      </section>
    </main>
  );
}
