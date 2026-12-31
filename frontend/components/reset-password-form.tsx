"use client";

import { FormEvent, useEffect, useState } from "react";
import { ApiError, resetPassword } from "@/lib/api";

export function ResetPasswordForm() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    setToken(new URLSearchParams(window.location.search).get("token") ?? "");
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("");
    if (password !== confirmation) {
      setMessage("گذرواژه و تکرار آن یکسان نیستند.");
      return;
    }
    setBusy(true);
    try {
      const result = await resetPassword(token, password);
      setMessage(result.message);
      setDone(true);
      setPassword("");
      setConfirmation("");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تغییر گذرواژه انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="identity-flow-shell">
      <section className="auth-panel">
        <a className="auth-back" href="/login">← بازگشت به ورود</a>
        <span className="eyebrow">Password reset</span>
        <h1>تنظیم گذرواژهٔ جدید</h1>
        {!token ? (
          <p className="auth-description">توکن بازیابی در نشانی صفحه وجود ندارد. از صفحهٔ بازیابی درخواست تازه‌ای ثبت کنید.</p>
        ) : done ? (
          <p className="auth-description" role="status">{message}</p>
        ) : (
          <form onSubmit={submit}>
            <label htmlFor="reset-password">گذرواژهٔ جدید</label>
            <input
              id="reset-password"
              type="password"
              autoComplete="new-password"
              minLength={12}
              maxLength={128}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <label htmlFor="reset-password-confirm">تکرار گذرواژه</label>
            <input
              id="reset-password-confirm"
              type="password"
              autoComplete="new-password"
              minLength={12}
              maxLength={128}
              required
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
            />
            <button className="auth-submit" type="submit" disabled={busy}>
              {busy ? "در حال ذخیره..." : "ثبت گذرواژهٔ جدید"}
            </button>
          </form>
        )}
        {message && !done && <p className="auth-message" role="status">{message}</p>}
        {done && <a className="auth-submit identity-flow-link" href="/login">ورود به حساب</a>}
      </section>
    </main>
  );
}
