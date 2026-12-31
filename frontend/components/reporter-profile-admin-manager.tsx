"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  ReporterProfileAdmin,
  ReporterProfileManagerInput,
  getReporterProfilesForAdmin,
  refreshAccessToken,
  saveReporterProfileForAdmin,
} from "@/lib/api";

export function ReporterProfileAdminManager() {
  const [profiles, setProfiles] = useState<ReporterProfileAdmin[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyUserId, setBusyUserId] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  async function load() {
    await refreshAccessToken();
    const rows = await getReporterProfilesForAdmin();
    setProfiles(rows);
  }

  useEffect(() => {
    let active = true;
    load().catch((error: unknown) => {
      if (active) setMessage(error instanceof ApiError ? error.message : "دریافت پروفایل‌های خبرنگاران انجام نشد.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  async function toggle(profile: ReporterProfileAdmin) {
    setBusyUserId(profile.user_id);
    setMessage("");
    const payload: ReporterProfileManagerInput = {
      slug: profile.slug,
      display_name: profile.display_name,
      job_title: profile.job_title,
      expertise: profile.expertise,
      biography: profile.biography,
      image_url: profile.image_url,
      is_public: !profile.is_public,
    };
    try {
      await saveReporterProfileForAdmin(profile.user_id, payload);
      setMessage(payload.is_public ? "پروفایل خبرنگار عمومی شد." : "پروفایل خبرنگار از دسترس عمومی خارج شد.");
      await load();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تغییر وضعیت پروفایل انجام نشد.");
    } finally {
      setBusyUserId(null);
    }
  }

  if (loading) return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری پروفایل‌ها...</p></main>;

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Editorial staff directory</span>
        <h1>مدیریت پروفایل خبرنگاران</h1>
        <p>پروفایل‌های خصوصی و عمومی کارکنان تحریریه را بررسی و وضعیت انتشار عمومی آن‌ها را کنترل کنید.</p>
        <div className="ai-safety-banner">
          <strong>کنترل انتشار عمومی</strong>
          <span>فقط حساب خبرنگار فعال و دارای نقش تحریریه می‌تواند پروفایل داشته باشد. اطلاعات خصوصی حساب در API عمومی منتشر نمی‌شود.</span>
        </div>
      </header>
      {message && <p className="newsroom-message" role="status">{message}</p>}
      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Reporter profiles</span><h2>فهرست کارکنان دارای پروفایل</h2></div>
          <span className="newsroom-count">{profiles.length} پروفایل</span>
        </div>
        {profiles.length === 0 ? <p className="news-empty">هنوز پروفایلی برای خبرنگاران ثبت نشده است.</p> : (
          <div className="reporter-admin-list">
            {profiles.map((profile) => (
              <article className="reporter-admin-row" key={profile.user_id}>
                <div className="reporter-admin-copy">
                  <strong>{profile.display_name}</strong>
                  <span>{profile.job_title || "بدون سمت ثبت‌شده"} · {profile.email}</span>
                  <code dir="ltr">/journalists/{profile.slug}</code>
                  <small>{profile.expertise.join("، ") || "بدون حوزه تخصصی"} · {profile.is_public ? "قابل مشاهده برای عموم" : "خصوصی"}</small>
                </div>
                <button
                  type="button"
                  className={profile.is_public ? "session-revoke-button" : "newsroom-primary-button"}
                  disabled={busyUserId !== null}
                  onClick={() => void toggle(profile)}
                >
                  {busyUserId === profile.user_id ? "در حال ذخیره..." : profile.is_public ? "خصوصی‌سازی" : "انتشار عمومی"}
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
