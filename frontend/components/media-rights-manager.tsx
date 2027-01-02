"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  ApiError,
  MediaAssetAdmin,
  MediaLicenseCode,
  MediaRightsStatus,
  MediaUsage,
  createMediaAsset,
  uploadMediaAsset,
  deactivateMediaAsset,
  getMediaAssets,
  reviewMediaAsset,
} from "@/lib/api";

const STATUS_LABEL: Record<MediaRightsStatus, string> = {
  pending: "در انتظار بررسی",
  cleared: "تأییدشده",
  restricted: "محدود",
  disputed: "مورد اختلاف",
  rejected: "ردشده",
  expired: "منقضی",
};

const LICENSES: { value: MediaLicenseCode; label: string }[] = [
  { value: "public_domain", label: "مالکیت عمومی" },
  { value: "cc0", label: "CC0" },
  { value: "cc_by_4_0", label: "CC BY 4.0" },
  { value: "cc_by_sa_4_0", label: "CC BY-SA 4.0" },
  { value: "cc_by_nc_4_0", label: "CC BY-NC 4.0" },
  { value: "cc_by_nd_4_0", label: "CC BY-ND 4.0" },
  { value: "cc_by_nc_sa_4_0", label: "CC BY-NC-SA 4.0" },
  { value: "editorial_permission", label: "مجوز تحریریه" },
  { value: "direct_permission", label: "اجازهٔ مستقیم صاحب حق" },
  { value: "all_rights_reserved", label: "تمام حقوق محفوظ" },
  { value: "custom", label: "مجوز اختصاصی" },
  { value: "unknown", label: "نامشخص" },
];

const USAGES: { value: MediaUsage; label: string }[] = [
  { value: "web", label: "وب‌سایت" },
  { value: "print", label: "چاپ" },
  { value: "social", label: "شبکه‌های اجتماعی" },
  { value: "newsletter", label: "خبرنامه" },
  { value: "broadcast", label: "پخش" },
  { value: "archive", label: "آرشیو" },
  { value: "internal", label: "استفادهٔ داخلی" },
];

function date(value: string | null) {
  return value ? new Date(value).toLocaleString("fa-IR") : "بدون تاریخ انقضا";
}

export function MediaRightsManager() {
  const [assets, setAssets] = useState<MediaAssetAdmin[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<MediaRightsStatus | "all">("all");
  const [permittedUses, setPermittedUses] = useState<MediaUsage[]>(["web"]);
  const [reviewNote, setReviewNote] = useState("");
  const [decision, setDecision] = useState<"cleared" | "restricted" | "disputed" | "rejected">("cleared");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selected = assets.find((asset) => asset.id === selectedId) ?? null;

  const load = useCallback(async () => {
    const rows = await getMediaAssets(filter === "all" ? undefined : filter);
    setAssets(rows);
    setSelectedId((current) => current && rows.some((asset) => asset.id === current)
      ? current
      : rows[0]?.id ?? null);
  }, [filter]);

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await load();
      } catch (reason) {
        if (active) setError(reason instanceof ApiError
          ? reason.message
          : "دریافت کتابخانهٔ رسانه انجام نشد.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, [load]);

  async function submitAsset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const articleSlug = String(form.get("article_slug") ?? "").trim();
    const versionText = String(form.get("version_number") ?? "").trim();
    const candidate = form.get("file");
    const file = candidate instanceof File && candidate.size > 0 ? candidate : null;
    const storageUrl = String(form.get("storage_url") ?? "").trim();

    if (Boolean(file) === Boolean(storageUrl)) {
      setError("یک فایل محلی یا یک URL امن HTTPS انتخاب کنید؛ هر دو یا هیچ‌کدام پذیرفته نیست.");
      return;
    }
    if (articleSlug && (!versionText || !Number.isInteger(Number(versionText)) || Number(versionText) < 1)) {
      setError("برای اتصال دارایی به خبر، شمارهٔ نسخهٔ معتبر نیز لازم است.");
      return;
    }
    if (file && !["image", "illustration", "infographic", "video", "audio", "document"].includes(String(form.get("media_type")))) {
      setError("آپلود مستقیم برای تصویر، ویدئو، صوت و PDF پشتیبانی می‌شود. قالب‌های سندی دیگر باید از منبع HTTPS کنترل‌شده ثبت شوند.");
      return;
    }
    if (!permittedUses.length) {
      setError("حداقل یک کاربرد مجاز باید انتخاب شود.");
      return;
    }

    setBusy(true);
    setError("");
    setNotice("");
    try {
      const common = {
        title: String(form.get("title") ?? "").trim(),
        media_type: String(form.get("media_type") ?? "image") as MediaAssetAdmin["media_type"],
        creator_name: String(form.get("creator_name") ?? "").trim(),
        rights_holder: String(form.get("rights_holder") ?? "").trim(),
        license_code: String(form.get("license_code") ?? "unknown") as MediaLicenseCode,
        permitted_uses: permittedUses,
        publication_restrictions: String(form.get("publication_restrictions") ?? "").trim(),
        required_attribution: String(form.get("required_attribution") ?? "").trim(),
        article_slug: articleSlug,
        version_number: articleSlug ? String(Number(versionText)) : "",
        usage_context: String(form.get("usage_context") ?? "web"),
        alt_text: String(form.get("alt_text") ?? "").trim(),
        caption: String(form.get("caption") ?? "").trim(),
      };

      let result: MediaAssetAdmin;
      if (file) {
        const multipart = new FormData();
        multipart.append("file", file);
        for (const [key, value] of Object.entries(common)) {
          if (key === "permitted_uses") {
            (value as MediaUsage[]).forEach((usage) => multipart.append("permitted_uses", usage));
          } else if (typeof value === "string" && value !== "") {
            multipart.append(key, value);
          }
        }
        for (const key of ["origin_url", "license_url", "evidence_url"] as const) {
          const value = String(form.get(key) ?? "").trim();
          if (value) multipart.append(key, value);
        }
        result = await uploadMediaAsset(multipart);
      } else {
        result = await createMediaAsset({
          ...common,
          storage_url: storageUrl,
          origin_url: String(form.get("origin_url") ?? "").trim() || null,
          license_url: String(form.get("license_url") ?? "").trim() || null,
          evidence_url: String(form.get("evidence_url") ?? "").trim() || null,
          article_slug: articleSlug || null,
          version_number: articleSlug ? Number(versionText) : null,
          usage_context: String(form.get("usage_context") ?? "web") as MediaUsage,
          alt_text: common.alt_text || null,
          caption: common.caption || null,
          publication_restrictions: common.publication_restrictions || null,
          required_attribution: common.required_attribution || null,
        });
      }
      // Apply the canonical mutation response immediately. A follow-up list
      // request must not be required for the newly-created asset to appear.
      setAssets((current) => [
        result,
        ...current.filter((asset) => asset.id !== result.id),
      ]);
      setSelectedId(result.id);
      setNotice(file
        ? "فایل با موفقیت اسکن شد و در قرنطینهٔ خصوصی به‌صورت امن ذخیره شد؛ برای انتشار هنوز تأیید مستقل حقوق لازم است."
        : "دارایی ثبت شد و تا زمان بررسی مستقل حقوق در وضعیت «در انتظار» باقی می‌ماند.");
      setPermittedUses(["web"]);
      event.currentTarget.reset();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت دارایی رسانه‌ای انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function review() {
    if (!selected) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const updated = await reviewMediaAsset(selected.id, {
        decision,
        note: reviewNote.trim() || null,
      });
      setAssets((current) => current.map((asset) => asset.id === updated.id ? updated : asset));
      setSelectedId(updated.id);
      setReviewNote("");
      setNotice("تصمیم حقوقی ثبت شد و در تاریخچهٔ ممیزی دارایی قرار گرفت.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت تصمیم حقوقی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function deactivate() {
    if (!selected) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const updated = await deactivateMediaAsset(selected.id);
      setAssets((current) => current.map((asset) => asset.id === updated.id ? updated : asset));
      setSelectedId(updated.id);
      setNotice("دارایی غیرفعال شد و دیگر در خروجی عمومی نمایش داده نمی‌شود.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "غیرفعال‌سازی دارایی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <span className="eyebrow">Media library · Rights clearance</span>
        <h1>کتابخانهٔ رسانه و حقوق انتشار</h1>
        <p>منبع، خالق، صاحب حق، مجوز، کاربردهای مجاز، محدودیت‌ها و مدرک اجازه برای هر دارایی ثبت می‌شود. ثبت دارایی مجوز انتشار نیست؛ انتشار به تأیید مستقل و منقضی‌نشدن حق استفاده وابسته است.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Register media</span><h2>ثبت دارایی رسانه‌ای</h2></div>
        </div>
        <form className="media-rights-form" onSubmit={submitAsset}>
          <div className="newsroom-form-grid">
            <label>عنوان دارایی<input name="title" required minLength={2} maxLength={200} /></label>
            <label>نوع رسانه
              <select name="media_type">
                <option value="image">تصویر</option><option value="video">ویدئو</option><option value="audio">صوت</option>
                <option value="illustration">تصویرسازی</option><option value="infographic">اینفوگرافیک</option>
                <option value="document">سند</option><option value="other">سایر</option>
              </select>
            </label>
            <label>آپلود فایل (JPEG / PNG / WebP / MP4 / MP3 / WAV / PDF، حداکثر ۲۰ مگابایت)
              <input name="file" type="file" accept=".jpg,.jpeg,.png,.webp,.mp4,.mp3,.wav,.pdf,image/jpeg,image/png,image/webp,video/mp4,audio/mpeg,audio/wav,application/pdf" />
            </label>
            <label>یا آدرس فایل HTTPS (برای منبع/مخزن خارجی)
              <input name="storage_url" type="url" dir="ltr" placeholder="https://cdn.example.com/media.jpg" />
            </label>
            <label>آدرس منبع اصلی<input name="origin_url" type="url" dir="ltr" placeholder="https://source.example.com" /></label>
            <label>نام خالق / عکاس<input name="creator_name" required minLength={2} maxLength={180} /></label>
            <label>صاحب حق نشر<input name="rights_holder" required minLength={2} maxLength={180} /></label>
            <label>نوع مجوز
              <select name="license_code">{LICENSES.map((license) => <option key={license.value} value={license.value}>{license.label}</option>)}</select>
            </label>
            <label>نشانی متن مجوز<input name="license_url" type="url" dir="ltr" placeholder="https://..." /></label>
            <label>نشانی مدرک اجازه / منبع<input name="evidence_url" type="url" dir="ltr" placeholder="https://..." /></label>
            <label>متن انتساب اجباری<input name="required_attribution" maxLength={1000} placeholder="Photo: Name / Agency, licence" /></label>
            <label>کاربرد اصلی در خبر
              <select name="usage_context">{USAGES.map((usage) => <option key={usage.value} value={usage.value}>{usage.label}</option>)}</select>
            </label>
            <label>Slug خبر (اختیاری)<input name="article_slug" dir="ltr" maxLength={160} /></label>
            <label>شمارهٔ نسخهٔ خبر<input name="version_number" type="number" min={1} step={1} /></label>
            <label>متن جایگزین (Alt)<input name="alt_text" maxLength={500} /></label>
            <label>کپشن<input name="caption" maxLength={2000} /></label>
          </div>
          <label>محدودیت‌های انتشار<textarea name="publication_restrictions" rows={2} maxLength={4000} placeholder="مثلاً عدم برش، عدم استفادهٔ تبلیغاتی، الزام ذکر منبع..." /></label>
          <fieldset className="media-rights-uses">
            <legend>کاربردهای مجاز (باید با مدرک مجوز مطابقت داشته باشند)</legend>
            {USAGES.map((usage) => (
              <label key={usage.value}>
                <input type="checkbox" checked={permittedUses.includes(usage.value)} onChange={(event) => {
                  setPermittedUses((current) => event.target.checked
                    ? [...current, usage.value]
                    : current.filter((value) => value !== usage.value));
                }} />
                {usage.label}
              </label>
            ))}
          </fieldset>
          <p className="tip-privacy-note">آپلود مستقیم فقط فرمت‌های مجاز را می‌پذیرد، فایل تصویر را بدون metadata بازکدگذاری می‌کند و پیش از ذخیره نهایی با ClamAV اسکن می‌کند. در صورت عدم دسترسی اسکنر، آپلود متوقف می‌شود. فایل‌ها خارج از web root نگهداری می‌شوند و تا تأیید مستقل حقوق و انتشار خبر قابل دریافت عمومی نیستند. URL خارجی هم فقط HTTPS است و سرور آن را واکشی نمی‌کند.</p>
          <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال ثبت..." : "ثبت دارایی و ارسال برای بررسی"}</button>
        </form>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Rights register</span><h2>فهرست دارایی‌ها</h2></div>
          <label>فیلتر وضعیت
            <select value={filter} onChange={(event) => setFilter(event.target.value as MediaRightsStatus | "all")}>
              <option value="all">همهٔ وضعیت‌ها</option>
              {Object.entries(STATUS_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
        </div>
        {loading ? <p className="news-empty">در حال دریافت فهرست...</p> : assets.length === 0 ? <p className="news-empty">دارایی‌ای در این فیلتر وجود ندارد.</p> : (
          <div className="media-rights-list">
            {assets.map((asset) => (
              <button type="button" className={"media-rights-item" + (selectedId === asset.id ? " selected" : "")}
                key={asset.id} onClick={() => setSelectedId(asset.id)}>
                <span><strong>{asset.title}</strong><small>{asset.creator_name} · {asset.rights_holder}</small></span>
                <span className={"media-rights-status status-" + asset.rights_status}>{STATUS_LABEL[asset.rights_status]}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {selected && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Rights record</span><h2>{selected.title}</h2></div>
            <span className={"media-rights-status status-" + selected.rights_status}>{STATUS_LABEL[selected.rights_status]}</span>
          </div>
          <div className="media-rights-detail">
            <p><strong>خالق:</strong> {selected.creator_name} · <strong>صاحب حق:</strong> {selected.rights_holder}</p>
            <p><strong>مجوز:</strong> {LICENSES.find((item) => item.value === selected.license_code)?.label ?? selected.license_code}</p>
            <p><strong>منبع فایل:</strong> {selected.upload_source === "uploaded" ? "آپلود داخلی" : "URL خارجی"} · <strong>اسکن:</strong> {selected.scan_status}</p>
            {selected.detected_mime_type && <p><strong>MIME تشخیص‌داده‌شده:</strong> {selected.detected_mime_type} · <strong>حجم:</strong> {selected.file_size_bytes?.toLocaleString("fa-IR")} بایت</p>}
            {selected.sha256_digest && <p><strong>SHA-256:</strong> <code dir="ltr">{selected.sha256_digest}</code></p>}

            <p><strong>کاربردهای مجاز:</strong> {selected.permitted_uses.map((use) => USAGES.find((item) => item.value === use)?.label ?? use).join("، ") || "ثبت نشده"}</p>
            <p><strong>مدرک:</strong> {selected.evidence_url ? <a href={selected.evidence_url} target="_blank" rel="noopener noreferrer">مشاهدهٔ مدرک</a> : "ثبت نشده"}</p>
            <p><strong>انقضا:</strong> {date(selected.rights_expires_at)}</p>
            {selected.rights_review_note && <p><strong>یادداشت بازبینی:</strong> {selected.rights_review_note}</p>}
            {selected.attachments.map((attachment) => (
              <p key={attachment.id}><strong>متصل به خبر:</strong> <a href={"/news/" + encodeURIComponent(attachment.article_slug)}>{attachment.article_slug}</a> · نسخهٔ {attachment.version_number} · {attachment.usage_context}</p>
            ))}
          </div>
          <div className="media-rights-review">
            <h3>تصمیم بازبین حقوق</h3>
            <label>تصمیم
              <select value={decision} onChange={(event) => setDecision(event.target.value as typeof decision)}>
                <option value="cleared">تأیید برای کاربردهای ثبت‌شده</option>
                <option value="restricted">محدودسازی</option>
                <option value="disputed">مورد اختلاف</option>
                <option value="rejected">رد استفاده</option>
              </select>
            </label>
            <label>یادداشت مستند بازبینی<textarea rows={3} value={reviewNote} onChange={(event) => setReviewNote(event.target.value)} maxLength={3000} placeholder="مدرک و محدودهٔ کاربرد بررسی‌شده..." /></label>
            <div className="media-rights-actions">
              <button type="button" className="newsroom-primary-button" disabled={busy || (decision !== "cleared" && !reviewNote.trim())}
                onClick={() => void review()}>
                {busy ? "در حال ثبت..." : "ثبت تصمیم حقوق"}
              </button>
              <button type="button" className="session-revoke-button" disabled={busy || !selected.is_active} onClick={() => void deactivate()}>
                غیرفعال‌سازی دارایی
              </button>
            </div>
          </div>
          <div className="reader-feedback-history">
            <h3>تاریخچهٔ حقوق و تغییرات</h3>
            {selected.history.map((event) => (
              <article className="reader-feedback-history-item" key={event.id}>
                <strong>{event.event_type}</strong>
                <p>{event.from_status ?? "—"} → {event.to_status ?? "—"}{event.note ? " · " + event.note : ""}</p>
                <time dateTime={event.created_at}>{date(event.created_at)}</time>
              </article>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
