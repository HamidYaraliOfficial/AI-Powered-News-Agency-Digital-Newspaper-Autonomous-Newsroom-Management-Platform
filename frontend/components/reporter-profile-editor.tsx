"use client";

import { FormEvent, useEffect, useState } from "react";
import { ApiError, ReporterProfileInput, getMyReporterProfile, refreshAccessToken, saveMyReporterProfile } from "@/lib/api";

const EMPTY: ReporterProfileInput = {
  slug: "",
  display_name: "",
  job_title: "",
  expertise: [],
  biography: "",
  image_url: "",
};

export function ReporterProfileEditor() {
  const [form, setForm] = useState<ReporterProfileInput>(EMPTY);
  const [expertiseText, setExpertiseText] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      await refreshAccessToken();
      try {
        const profile = await getMyReporterProfile();
        if (!active) return;
        setForm({
          slug: profile.slug,
          display_name: profile.display_name,
          job_title: profile.job_title ?? "",
          expertise: profile.expertise ?? [],
          biography: profile.biography ?? "",
          image_url: profile.image_url ?? "",
        });
        setExpertiseText((profile.expertise ?? []).join(", "));
        setIsPublic(profile.is_public);
        setMessage(profile.is_public
          ? "پروفایل عمومی شما فعال است."
          : "پروفایل ذخیره شده اما هنوز برای انتشار عمومی تأیید نشده است.");
      } catch (error) {
        if (active && error instanceof ApiError && error.status === 404) {
          setMessage("هنوز پروفایل عمومی برای شما ایجاد نشده است.");
        } else if (active) {
          setMessage(error instanceof Error ? error.message : "دریافت پروفایل انجام نشد.");
        }
      }
    }
    load().finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  function update<K extends keyof ReporterProfileInput>(key: K, value: ReporterProfileInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(form.slug.trim())) {
      setMessage("نشانی پروفایل باید از حروف کوچک انگلیسی، عدد و خط تیره تشکیل شود.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await saveMyReporterProfile({
        ...form,
        slug: form.slug.trim(),
        display_name: form.display_name.trim(),
        expertise: expertiseText.split(",").map((item) => item.trim()).filter(Boolean).slice(0, 12),
      });
      setForm({
        slug: result.slug,
        display_name: result.display_name,
        job_title: result.job_title ?? "",
        expertise: result.expertise,
        biography: result.biography ?? "",
        image_url: result.image_url ?? "",
      });
      setExpertiseText(result.expertise.join(", "));
      setIsPublic(result.is_public);
      setMessage(result.is_public
        ? "پروفایل با موفقیت به‌روزرسانی شد."
        : "پروفایل ذخیره شد؛ انتشار عمومی نیازمند تأیید مدیر خبرگزاری است.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ذخیره پروفایل انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری پروفایل...</p></main>;

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Journalist profile</span>
        <h1>پروفایل عمومی خبرنگار</h1>
        <p>اطلاعاتی را مدیریت کنید که در صفحه عمومی خبرنگار و کنار آثار منتشرشده نمایش داده می‌شود.</p>
        <div className="ai-safety-banner">
          <strong>{isPublic ? "پروفایل عمومی فعال است" : "پروفایل در انتظار بررسی مدیر"}</strong>
          <span>ایمیل، شماره تماس، شناسه حساب، وضعیت ورود و سایر اطلاعات خصوصی کارکنان در این صفحه عمومی نمایش داده نمی‌شود.</span>
        </div>
      </header>
      {message && <p className="newsroom-message" role="status">{message}</p>}
      <section className="newsroom-panel">
        <form className="newsroom-form" onSubmit={submit}>
          <div className="newsroom-form-grid">
            <label>نام نمایشی
              <input required minLength={2} maxLength={180} value={form.display_name} onChange={(event) => update("display_name", event.target.value)} />
            </label>
            <label>نشانی اختصاصی پروفایل
              <input required dir="ltr" pattern="[a-z0-9]+(-[a-z0-9]+)*" maxLength={160} value={form.slug} onChange={(event) => update("slug", event.target.value)} placeholder="reporter-name" />
            </label>
            <label>سمت
              <input maxLength={120} value={form.job_title ?? ""} onChange={(event) => update("job_title", event.target.value)} placeholder="خبرنگار فناوری" />
            </label>
            <label>حوزه‌های تخصصی (با ویرگول جدا کنید)
              <input value={expertiseText} onChange={(event) => setExpertiseText(event.target.value)} placeholder="فناوری، امنیت شبکه، اقتصاد دیجیتال" />
            </label>
            <label className="full-span">بیوگرافی عمومی
              <textarea rows={5} maxLength={5000} value={form.biography ?? ""} onChange={(event) => update("biography", event.target.value)} />
            </label>
            <label className="full-span">آدرس تصویر پروفایل
              <input type="url" dir="ltr" value={form.image_url ?? ""} onChange={(event) => update("image_url", event.target.value)} placeholder="https://..." />
            </label>
          </div>
          <div className="newsroom-form-actions">
            <button type="submit" className="newsroom-primary-button" disabled={busy}>{busy ? "در حال ذخیره..." : "ذخیره پروفایل"}</button>
            {form.slug && <a className="auth-secondary-action" href={"/journalists/" + encodeURIComponent(form.slug)}>پیش‌نمایش مسیر پروفایل</a>}
          </div>
        </form>
      </section>
    </main>
  );
}
