"use client";

import { useState } from "react";
import {
  ApiError,
  confirmNewsletter,
  unsubscribeNewsletter,
} from "@/lib/api";

type ActionKind = "confirm" | "unsubscribe";

export function NewsletterTokenAction({
  kind,
  token,
}: {
  kind: ActionKind;
  token: string;
}) {
  const [busy, setBusy] = useState(false);
  const [complete, setComplete] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function execute() {
    if (!token || busy || complete) return;
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const response = kind === "confirm"
        ? await confirmNewsletter(token)
        : await unsubscribeNewsletter(token);
      setMessage(response.message);
      setComplete(true);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "درخواست انجام نشد یا لینک معتبر نیست.");
    } finally {
      setBusy(false);
    }
  }

  const isConfirm = kind === "confirm";
  return (
    <main className="newsletter-action-shell">
      <a className="auth-back" href="/">← بازگشت به روزنامه</a>
      <span className="eyebrow">Newsletter preferences</span>
      <h1>{isConfirm ? "تأیید عضویت در خبرنامه" : "لغو اشتراک خبرنامه"}</h1>
      <p>
        {isConfirm
          ? "برای فعال‌کردن دریافت خبرنامه، عضویت خود را تأیید کنید."
          : "با تأیید این مرحله، ارسال خبرنامه به نشانی ایمیل شما متوقف می‌شود."}
      </p>
      {!token ? (
        <p className="newsletter-error" role="alert">توکن این لینک وجود ندارد. لینک کامل داخل ایمیل را باز کنید.</p>
      ) : complete ? (
        <p className="newsletter-feedback" role="status">{message}</p>
      ) : (
        <>
          {error && <p className="newsletter-error" role="alert">{error}</p>}
          <button
            type="button"
            className="newsroom-primary-button"
            disabled={busy}
            onClick={() => void execute()}
          >
            {busy
              ? "در حال پردازش..."
              : isConfirm
                ? "تأیید عضویت"
                : "لغو اشتراک"}
          </button>
        </>
      )}
      <p className="newsletter-action-footnote">
        این لینک یک‌بارمصرف است. آن را با دیگران به اشتراک نگذارید.
      </p>
    </main>
  );
}
