"use client";

import { useEffect, useState } from "react";
import { ApiError, NotificationPreferences, getNotificationPreferences, saveNotificationPreferences } from "@/lib/api";

export function NotificationPreferencesPanel() {
  const [preferences, setPreferences] = useState<NotificationPreferences | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    getNotificationPreferences().then((result) => {
      if (active) setPreferences(result);
    }).catch((reason) => {
      if (active) setMessage(reason instanceof ApiError ? reason.message : "دریافت ترجیحات اعلان ناموفق بود.");
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []);

  async function save() {
    if (!preferences) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await saveNotificationPreferences({
        assignment_notifications: preferences.assignment_notifications,
        feedback_notifications: preferences.feedback_notifications,
        message_notifications: preferences.message_notifications,
        breaking_news_notifications: preferences.breaking_news_notifications,
        comment_notifications: preferences.comment_notifications,
        daily_digest_notifications: preferences.daily_digest_notifications,
      });
      setPreferences(result);
      setMessage("ترجیحات اعلان ذخیره شد.");
    } catch (reason) {
      setMessage(reason instanceof ApiError ? reason.message : "ذخیرهٔ ترجیحات انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="newsroom-panel notification-preferences-panel">
      <div className="newsroom-panel-heading"><div><span className="eyebrow">Notification preferences</span><h2>تنظیمات اعلان</h2></div></div>
      {loading ? <p className="news-empty">در حال بارگذاری...</p> : preferences ? (
        <>
          <div className="notification-preference-options">
            <label><input type="checkbox" checked={preferences.assignment_notifications}
              onChange={(event) => setPreferences({ ...preferences, assignment_notifications: event.target.checked })} />
              اعلان واگذاری و تغییر وضعیت وظایف</label>
            <label><input type="checkbox" checked={preferences.feedback_notifications}
              onChange={(event) => setPreferences({ ...preferences, feedback_notifications: event.target.checked })} />
              اعلان ارجاع شکایت و درخواست اصلاح</label>
            <label><input type="checkbox" checked={preferences.message_notifications}
              onChange={(event) => setPreferences({ ...preferences, message_notifications: event.target.checked })} />
              اعلان پیام جدید در گفت‌وگوهای تحریریه</label>
            <label><input type="checkbox" checked={preferences.breaking_news_notifications}
              onChange={(event) => setPreferences({ ...preferences, breaking_news_notifications: event.target.checked })} />
              اعلان ثبت و تغییر اخبار فوری</label>
            <label><input type="checkbox" checked={preferences.comment_notifications}
              onChange={(event) => setPreferences({ ...preferences, comment_notifications: event.target.checked })} />
              اعلان تصمیم‌های نظارتی دربارهٔ دیدگاه‌های من و محدودیت ثبت دیدگاه</label>
            <label><input type="checkbox" checked={preferences.daily_digest_notifications}
              onChange={(event) => setPreferences({ ...preferences, daily_digest_notifications: event.target.checked })} />
              دریافت خلاصهٔ روزانهٔ اعلان‌های خوانده‌نشده از طریق ایمیل (ارسال روزانه ساعت ۰۸:۰۰ UTC)</label>
          </div>
          <button type="button" className="newsroom-primary-button" disabled={busy} onClick={() => void save()}>
            {busy ? "در حال ذخیره..." : "ذخیرهٔ ترجیحات"}
          </button>
        </>
      ) : <p className="news-error">دادهٔ تنظیمات در دسترس نیست.</p>}
      {message && <p className="tip-privacy-note" role="status">{message}</p>}
    </section>
  );
}
