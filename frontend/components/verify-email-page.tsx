"use client";

import { useEffect, useState } from "react";
import { ApiError, verifyEmail } from "@/lib/api";

export function VerifyEmailPage() {
  const [message, setMessage] = useState("در حال بررسی پیوند تأیید ایمیل...");
  const [done, setDone] = useState(false);

  useEffect(() => {
    let active = true;
    const token = new URLSearchParams(window.location.search).get("token");
    if (!token) {
      setMessage("پیوند تأیید معتبر نیست یا توکن آن وجود ندارد.");
      return;
    }
    verifyEmail(token)
      .then((result) => {
        if (active) {
          setMessage(result.message);
          setDone(true);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setMessage(error instanceof ApiError ? error.message : "تأیید ایمیل انجام نشد.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="identity-flow-shell">
      <section className="auth-panel">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Email verification</span>
        <h1>تأیید نشانی ایمیل</h1>
        <p className="auth-description" role="status">{message}</p>
        {done && <a className="auth-submit identity-flow-link" href="/login">ورود به حساب</a>}
      </section>
    </main>
  );
}
