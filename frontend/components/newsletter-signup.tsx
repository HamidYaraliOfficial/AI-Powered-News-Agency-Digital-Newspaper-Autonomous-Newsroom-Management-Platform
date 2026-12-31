"use client";

import { FormEvent, useState } from "react";
import { ApiError, subscribeNewsletter } from "@/lib/api";

export function NewsletterSignup() {
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const result = await subscribeNewsletter(email, consent);
      setMessage(result.message);
      setEmail("");
      setConsent(false);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "درخواست عضویت ارسال نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="newsletter-signup" aria-labelledby="newsletter-title">
      <div>
        <span className="eyebrow">Didban newsletter</span>
        <h2 id="newsletter-title">خبرهای مهم را مستقیم دریافت کنید</h2>
        <p>عضویت پس از تأیید ایمیل فعال می‌شود. در هر زمان می‌توانید اشتراک را لغو کنید.</p>
      </div>
      <form onSubmit={submit}>
        <label className="newsletter-email-label">
          نشانی ایمیل
          <input
            type="email"
            autoComplete="email"
            required
            maxLength={320}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="name@example.com"
            dir="ltr"
          />
        </label>
        <label className="newsletter-consent">
          <input
            type="checkbox"
            checked={consent}
            onChange={(event) => setConsent(event.target.checked)}
            required
          />
          <span>
            رضایت می‌دهم خبرنامهٔ دیدبان را از طریق ایمیل دریافت کنم و می‌دانم عضویت تا زمان تأیید ایمیل فعال نمی‌شود.
          </span>
        </label>
        <button type="submit" className="newsroom-primary-button" disabled={busy || !consent}>
          {busy ? "در حال ارسال..." : "ارسال لینک تأیید"}
        </button>
        {message && <p className="newsletter-feedback" role="status">{message}</p>}
        {error && <p className="newsletter-error" role="alert">{error}</p>}
      </form>
    </section>
  );
}
