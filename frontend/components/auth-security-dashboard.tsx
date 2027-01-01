"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  AuthSecurityDashboard,
  getAuthSecurityDashboard,
} from "@/lib/api";

function count(value: number): string {
  return value.toLocaleString("fa-IR");
}

function timestamp(value: string | null): string {
  if (!value) return "ثبت نشده";
  return new Date(value).toLocaleString("fa-IR");
}

function MetricCard({
  label,
  value,
  note,
}: {
  label: string;
  value: number;
  note: string;
}) {
  return (
    <article className="performance-kpi">
      <span className="performance-kpi-label">{label}</span>
      <strong className="performance-kpi-value">{count(value)}</strong>
      <small className="performance-kpi-note">{note}</small>
    </article>
  );
}

export function AuthSecurityDashboardManager() {
  const [periodHours, setPeriodHours] = useState(24);
  const [data, setData] = useState<AuthSecurityDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    getAuthSecurityDashboard(periodHours)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        setError(
          reason instanceof ApiError
            ? reason.status === 403
              ? "این داشبورد فقط برای مدیرکل قابل دسترسی است."
              : reason.message
            : "دریافت گزارش امنیت حساب‌ها انجام نشد.",
        );
      })
      .finally(() => {
        if (active) {
          setLoading(false);
          setRefreshing(false);
        }
      });
    return () => {
      active = false;
    };
  }, [periodHours, refreshKey]);

  function refresh() {
    setRefreshing(true);
    setRefreshKey((current) => current + 1);
  }

  return (
    <main className="site-shell performance-dashboard auth-security-dashboard">
      <header className="browser-header performance-header">
        <div>
          <a className="auth-back" href="/admin/rbac">← بازگشت به مدیریت نقش‌ها</a>
          <span className="eyebrow">Authentication · Abuse monitoring</span>
          <h1>پایش امنیت حساب‌ها</h1>
          <p>وضعیت تلاش‌های ورود، قفل حساب و اثرانگشت‌های محرمانهٔ رویدادهای احراز هویت.</p>
        </div>
        <div className="performance-header-actions">
          <label className="performance-period">
            بازهٔ پایش
            <select
              value={periodHours}
              onChange={(event) => setPeriodHours(Number(event.target.value))}
              disabled={loading || refreshing}
            >
              <option value={24}>۲۴ ساعت</option>
              <option value={72}>۷۲ ساعت</option>
              <option value={168}>۷ روز</option>
            </select>
          </label>
          <button
            type="button"
            className="newsroom-primary-button"
            disabled={loading || refreshing}
            onClick={refresh}
          >
            {refreshing ? "در حال به‌روزرسانی..." : "به‌روزرسانی"}
          </button>
        </div>
      </header>

      {loading && <p className="news-empty">در حال بارگذاری شاخص‌های امنیت احراز هویت...</p>}
      {error && <p className="news-error" role="alert">{error}</p>}

      {data && !loading && (
        <>
          <section className="auth-security-summary">
            <div className="performance-kpi-grid">
              <MetricCard
                label="تلاش ناموفق ورود"
                value={data.failed_logins}
                note={`در ${count(data.period_hours)} ساعت اخیر`}
              />
              <MetricCard
                label="قفل حساب جدید"
                value={data.lockout_events}
                note="ورود به آستانهٔ قفل مرحله‌ای"
              />
              <MetricCard
                label="تلاش در زمان قفل"
                value={data.blocked_attempts}
                note="رمز صحیح یا ناصحیح، بدون تمدید قفل"
              />
              <MetricCard
                label="حساب قفل‌شدهٔ فعال"
                value={data.active_locked_accounts}
                note="وضعیت فعلی دیتابیس"
              />
            </div>
          </section>

          <section className="newsroom-panel">
            <div className="performance-section-heading">
              <h2>حساب‌های دارای قفل فعال</h2>
              <p>ایمیل‌ها ماسک شده‌اند؛ بازیابی حساب از مسیر رسمی Password Reset انجام می‌شود.</p>
            </div>
            {data.locked_accounts.length === 0 ? (
              <p className="performance-empty">در حال حاضر حساب قفل‌شدهٔ فعالی وجود ندارد.</p>
            ) : (
              <div className="performance-table-wrap">
                <table className="performance-table auth-security-table">
                  <thead>
                    <tr>
                      <th>حساب</th>
                      <th>شناسهٔ داخلی</th>
                      <th>تعداد شکست</th>
                      <th>پایان قفل</th>
                      <th>آخرین شکست</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.locked_accounts.map((account) => (
                      <tr key={account.user_id}>
                        <td>{account.masked_email}</td>
                        <td dir="ltr">{account.user_id}</td>
                        <td>{count(account.failed_attempts)}</td>
                        <td>{timestamp(account.locked_until)}</td>
                        <td>{timestamp(account.last_failed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="auth-security-fingerprint-grid">
            <section className="newsroom-panel">
              <div className="performance-section-heading">
                <h2>اثر انگشت حساب‌ها</h2>
                <p>فقط ۱۶ نویسهٔ اول HMAC؛ ایمیل خام در پاسخ نیست.</p>
              </div>
              {data.top_account_fingerprints.length === 0 ? (
                <p className="performance-empty">رویداد احراز هویت ثبت نشده است.</p>
              ) : (
                <div className="performance-table-wrap">
                  <table className="performance-table auth-security-table">
                    <thead>
                      <tr>
                        <th>HMAC</th>
                        <th>کل رخداد</th>
                        <th>شکست</th>
                        <th>قفل</th>
                        <th>تلاش مسدود</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.top_account_fingerprints.map((item) => (
                        <tr key={item.fingerprint_prefix}>
                          <td dir="ltr"><code>{item.fingerprint_prefix}…</code></td>
                          <td>{count(item.event_count)}</td>
                          <td>{count(item.failed_attempts)}</td>
                          <td>{count(item.lockout_events)}</td>
                          <td>{count(item.blocked_attempts)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="newsroom-panel">
              <div className="performance-section-heading">
                <h2>اثر انگشت کلاینت‌ها</h2>
                <p>IP خام یا نام میزبان در این گزارش نمایش داده نمی‌شود.</p>
              </div>
              {data.top_client_fingerprints.length === 0 ? (
                <p className="performance-empty">اثر انگشت کلاینتی برای این بازه ثبت نشده است.</p>
              ) : (
                <div className="performance-table-wrap">
                  <table className="performance-table auth-security-table">
                    <thead>
                      <tr>
                        <th>HMAC</th>
                        <th>کل رخداد</th>
                        <th>شکست</th>
                        <th>قفل</th>
                        <th>تلاش مسدود</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.top_client_fingerprints.map((item) => (
                        <tr key={item.fingerprint_prefix}>
                          <td dir="ltr"><code>{item.fingerprint_prefix}…</code></td>
                          <td>{count(item.event_count)}</td>
                          <td>{count(item.failed_attempts)}</td>
                          <td>{count(item.lockout_events)}</td>
                          <td>{count(item.blocked_attempts)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </section>

          <aside className="performance-definition-note">
            <strong>محدودیت‌های گزارش</strong>
            <p>
              داده‌ها از رویدادهای Audit و وضعیت جاری حساب‌ها محاسبه می‌شوند.
              حداکثر ۵۰۰۰ رویداد اخیر برای رتبه‌بندی اثرانگشت‌ها خوانده می‌شود؛
              اگر حجم بازه بیشتر باشد، نشانگر نمونه‌برداری فعال خواهد شد.
            </p>
            {data.event_sample_truncated && (
              <p role="status">حجم رخدادها از سقف نمونه‌برداری بیشتر است؛ شمارنده‌های رخداد بر اساس نمونهٔ محدودشده محاسبه شده‌اند.</p>
            )}
            <small>آخرین محاسبه: {timestamp(data.generated_at)}</small>
          </aside>
        </>
      )}
    </main>
  );
}
