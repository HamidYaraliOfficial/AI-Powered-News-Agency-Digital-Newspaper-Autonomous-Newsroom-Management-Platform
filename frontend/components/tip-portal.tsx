"use client";

import { FormEvent, useState } from "react";
import {
  ApiError,
  getNewsTipStatus,
  NewsTipStatus,
  submitNewsTip,
} from "@/lib/api";

const tipStatusLabels: Record<string, string> = {
  received: "دریافت‌شده",
  initial_review: "بررسی اولیه",
  assigned: "ارجاع‌شده",
  under_investigation: "در حال بررسی",
  more_information_required: "نیازمند اطلاعات بیشتر",
  accepted: "پذیرفته‌شده",
  rejected: "پذیرفته‌نشده",
  closed: "بسته‌شده",
};

export function TipPortal() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  const [location, setLocation] = useState("");
  const [confidential, setConfidential] = useState(true);
  const [consent, setConsent] = useState(false);
  const [trackingCode, setTrackingCode] = useState("");
  const [resultCode, setResultCode] = useState("");
  const [statusResult, setStatusResult] = useState<NewsTipStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setResultCode("");
    try {
      const result = await submitNewsTip({
        reporter_name: name || null,
        contact_email: email || null,
        title,
        description,
        category: category || null,
        event_location: location || null,
        confidentiality: confidential,
        consent,
      });
      setResultCode(result.tracking_code);
      setTrackingCode(result.tracking_code);
      setStatusResult({
        status: result.status,
        public_note: null,
        created_at: result.created_at,
        updated_at: result.created_at,
      });
      setTitle("");
      setDescription("");
      setMessage("سوژه ثبت شد. کد رهگیری را در جای امن نگهداری کنید؛ بازیابی آن از طریق ایمیل انجام نمی‌شود.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ارسال سوژه انجام نشد. اتصال را بررسی کنید.");
    } finally {
      setBusy(false);
    }
  }

  async function track(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setStatusResult(null);
    try {
      const result = await getNewsTipStatus(trackingCode.trim());
      setStatusResult(result);
      setMessage("آخرین وضعیت پرونده دریافت شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "رهگیری پرونده انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="tip-portal">
      <header className="tip-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Reader submissions</span>
        <h1>ارسال سوژه به تحریریه</h1>
        <p>اطلاعات و مستندات خود را برای بررسی اولیه در اختیار تحریریه قرار دهید. ارسال سوژه به‌معنای پذیرش یا انتشار آن نیست.</p>
      </header>

      {message && <p className="tip-message" role="status">{message}</p>}

      {resultCode && (
        <section className="tip-code-panel">
          <span className="eyebrow">کد رهگیری محرمانه</span>
          <p>این کد فقط در همین پاسخ نمایش داده می‌شود. آن را ذخیره کنید و در اختیار افراد دیگر قرار ندهید.</p>
          <code dir="ltr">{resultCode}</code>
        </section>
      )}

      <section className="tip-panel">
        <div className="tip-panel-title"><span className="eyebrow">New submission</span><h2>فرم ارسال سوژه</h2></div>
        <form className="tip-form" onSubmit={submit}>
          <div className="tip-form-grid">
            <label>نام (اختیاری)<input maxLength={200} value={name} onChange={(event) => setName(event.target.value)} /></label>
            <label>ایمیل تماس (اختیاری)<input type="email" dir="ltr" maxLength={320} value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            <label className="tip-full">عنوان سوژه<input required minLength={8} maxLength={250} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
            <label>دسته‌بندی پیشنهادی<input maxLength={120} value={category} onChange={(event) => setCategory(event.target.value)} /></label>
            <label>مکان رویداد (اختیاری)<input maxLength={250} value={location} onChange={(event) => setLocation(event.target.value)} /></label>
            <label className="tip-full">شرح سوژه<textarea required minLength={30} maxLength={20000} rows={8} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
          </div>
          <label className="tip-check"><input type="checkbox" checked={confidential} onChange={(event) => setConfidential(event.target.checked)} /> درخواست بررسی محرمانهٔ هویت ارسال‌کننده</label>
          <label className="tip-check"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} required /> تأیید می‌کنم که اطلاعات را با آگاهی از سیاست بررسی و نگهداری سوژه ارسال می‌کنم.</label>
          <button className="tip-submit" type="submit" disabled={busy || !consent}>
            {busy ? "در حال ارسال..." : "ارسال سوژه"}
          </button>
        </form>
        <p className="tip-privacy-note">از طریق این فرم اسناد یا فایل ضمیمه نمی‌شود. اطلاعات تماس در پاسخ عمومی رهگیری نمایش داده نمی‌شود؛ دسترسی داخلی به جزئیات حساس محدود است. سازوکار نگهداری و حذف داده‌ها باید پیش از بهره‌برداری عملیاتی تکمیل شود.</p>
      </section>

      <section className="tip-panel">
        <div className="tip-panel-title"><span className="eyebrow">Case tracking</span><h2>پیگیری وضعیت سوژه</h2></div>
        <form className="tip-track-form" onSubmit={track}>
          <label htmlFor="tip-tracking-code">کد رهگیری<input id="tip-tracking-code" dir="ltr" minLength={32} maxLength={128} required value={trackingCode} onChange={(event) => setTrackingCode(event.target.value)} placeholder="Tracking code" /></label>
          <button className="tip-submit" type="submit" disabled={busy || trackingCode.trim().length < 32}>
            {busy ? "در حال بررسی..." : "پیگیری"}
          </button>
        </form>
        {statusResult && (
          <div className="tip-status-result" aria-live="polite">
            <span className="tip-status-pill">{tipStatusLabels[statusResult.status] ?? statusResult.status}</span>
            <p>{statusResult.public_note || "برای این پرونده توضیح عمومی جدیدی ثبت نشده است."}</p>
            <small>آخرین به‌روزرسانی: {new Date(statusResult.updated_at).toLocaleString("fa-IR")}</small>
          </div>
        )}
      </section>
    </main>
  );
}
