"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  EditorialPerformanceSummary,
  getPerformanceSummary,
} from "@/lib/api";

type WindowDays = 7 | 30 | 90;

function number(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("fa-IR", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);
}

function percent(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : number(value, 1) + "٪";
}

function hours(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : number(value, 1) + " ساعت";
}

function money(value: number | null | undefined): string {
  return value === null || value === undefined
    ? "—"
    : "$" + new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 }).format(value);
}

function date(value: string): string {
  return new Date(value).toLocaleString("fa-IR");
}

function KPI({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <article className="performance-kpi">
      <span className="performance-kpi-label">{label}</span>
      <strong className="performance-kpi-value">{value}</strong>
      {note && <small className="performance-kpi-note">{note}</small>}
    </article>
  );
}

function Table({
  headers,
  children,
  empty,
}: {
  headers: string[];
  children: React.ReactNode;
  empty: boolean;
}) {
  return (
    <div className="performance-table-wrap">
      {empty ? (
        <p className="performance-empty">در این بازه داده‌ای برای نمایش ثبت نشده است.</p>
      ) : (
        <table className="performance-table">
          <thead><tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr></thead>
          <tbody>{children}</tbody>
        </table>
      )}
    </div>
  );
}

export function PerformanceDashboard() {
  const [windowDays, setWindowDays] = useState<WindowDays>(30);
  const [data, setData] = useState<EditorialPerformanceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    getPerformanceSummary(windowDays)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        setError(
          reason instanceof ApiError
            ? reason.message
            : "دریافت گزارش عملکرد انجام نشد.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [windowDays]);

  const editorial = data?.editorial;
  const ai = data?.ai;
  const windowLabel = useMemo(
    () => windowDays === 7 ? "۷ روز گذشته" : windowDays === 30 ? "۳۰ روز گذشته" : "۹۰ روز گذشته",
    [windowDays],
  );

  return (
    <main className="site-shell performance-dashboard">
      <header className="browser-header performance-header">
        <div>
          <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
          <span className="eyebrow">Editorial intelligence · Management reporting</span>
          <h1>داشبورد عملکرد تحریریه و عامل‌های AI</h1>
          <p>گزارش عملیاتی از تولید و انتشار، اصلاحات، چرخهٔ تخصیص، و مصرف واقعی عامل‌های هوشمند.</p>
        </div>
        <label className="performance-period">
          بازهٔ گزارش
          <select value={windowDays} onChange={(event) => setWindowDays(Number(event.target.value) as WindowDays)}>
            <option value={7}>۷ روز گذشته</option>
            <option value={30}>۳۰ روز گذشته</option>
            <option value={90}>۹۰ روز گذشته</option>
          </select>
        </label>
      </header>

      {loading && <p className="news-empty">در حال محاسبهٔ شاخص‌ها از داده‌های ثبت‌شده...</p>}
      {error && <p className="news-error" role="alert">{error}</p>}

      {!loading && data && (
        <>
          <div className="performance-ai-status">
            <span>بازه: {windowLabel}</span>
            <span>شروع: {date(data.window_start)}</span>
            <span>تولید گزارش: {date(data.generated_at)}</span>
          </div>

          <section className="newsroom-panel">
            <div className="performance-section-heading">
              <h2>خلاصهٔ عملکرد تحریریه</h2>
              <p>شاخص‌ها بر اساس خبر و رویدادهای ثبت‌شده در سامانه محاسبه شده‌اند.</p>
            </div>
            <div className="performance-kpi-grid">
              <KPI label="اخبار ایجادشده" value={number(editorial?.articles_created)} />
              <KPI label="اخبار منتشرشده" value={number(editorial?.articles_published)} />
              <KPI label="اخبار اصلاح‌شده" value={number(editorial?.corrected_published_articles)} />
              <KPI label="نرخ اصلاح خبر" value={percent(editorial?.correction_rate)} note="تعداد خبرهای منتشرشدهٔ اصلاح‌شده به کل خبرهای منتشرشده" />
              <KPI label="میانگین زمان تا انتشار" value={hours(editorial?.average_hours_to_publish)} />
              <KPI label="نسخه‌های ایجادشده" value={number(editorial?.versions_created)} />
              <KPI label="انتشار زمان‌بندی‌شده" value={number(editorial?.scheduled_articles_published)} />
              <KPI label="انتشار دیرهنگام" value={number(editorial?.scheduled_publish_late)} />
              <KPI label="انتشار به‌موقع" value={percent(editorial?.scheduled_on_time_rate)} />
              <KPI label="وظایف تخصیص‌یافته" value={number(editorial?.assignments_created)} />
              <KPI label="تخصیص‌های تکمیل‌شده" value={number(editorial?.assignments_completed_in_window)} />
              <KPI label="تخصیص‌های لغوشده" value={number(editorial?.assignments_cancelled_in_window)} />
              <KPI label="تخصیص‌های عقب‌افتادهٔ فعلی" value={number(editorial?.assignments_overdue_now)} />
              <KPI label="نرخ تکمیل تخصیص" value={percent(editorial?.assignment_completion_rate)} />
              <KPI label="میانگین زمان تکمیل تخصیص" value={hours(editorial?.average_assignment_completion_hours)} />
              <KPI label="اخبار پس‌گرفته‌شده" value={number(editorial?.published_articles_retracted)} />
            </div>
          </section>

          <section className="newsroom-panel">
            <div className="performance-section-heading">
              <h2>عملکرد خبرنگاران</h2>
              <p>نرخ/سرعت بر پایهٔ فعالیت ثبت‌شده؛ نه ارزیابی کیفی محتوای خبر.</p>
            </div>
            <Table
              empty={data.reporters.length === 0}
              headers={["خبرنگار", "ایجاد", "انتشار", "اصلاح‌شده", "نسخه", "میانگین انتشار", "تخصیص تکمیل", "عقب‌افتاده"]}
            >
              {data.reporters.map((item) => (
                <tr key={item.user_id}>
                  <td>{item.display_name}</td>
                  <td>{number(item.articles_created)}</td>
                  <td>{number(item.articles_published)}</td>
                  <td>{number(item.corrected_published_articles)}</td>
                  <td>{number(item.versions_created)}</td>
                  <td>{hours(item.average_hours_to_publish)}</td>
                  <td>{number(item.assignments_completed_in_window)}</td>
                  <td>{number(item.assignments_overdue)}</td>
                </tr>
              ))}
            </Table>
          </section>

          <section className="newsroom-panel">
            <div className="performance-section-heading">
              <h2>عملکرد بخش‌ها (بر اساس دسته‌بندی)</h2>
              <p>در مدل فعلی، دسته‌بندی خبر نمایندهٔ بخش تحریریه است؛ دپارتمان مستقل هنوز وجود ندارد.</p>
            </div>
            <Table
              empty={data.sections.length === 0}
              headers={["دسته‌بندی", "ایجاد", "انتشار", "اصلاح‌شده", "نسخه", "میانگین انتشار"]}
            >
              {data.sections.map((item) => (
                <tr key={item.category_id ?? "uncategorized"}>
                  <td>{item.category_name}</td>
                  <td>{number(item.articles_created)}</td>
                  <td>{number(item.articles_published)}</td>
                  <td>{number(item.corrected_published_articles)}</td>
                  <td>{number(item.versions_created)}</td>
                  <td>{hours(item.average_hours_to_publish)}</td>
                </tr>
              ))}
            </Table>
          </section>

          <section className="newsroom-panel">
            <div className="performance-section-heading">
              <h2>سرعت رسیدگی به تخصیص‌ها</h2>
              <p>تخصیص‌ها بر اساس مسئول ثبت‌شده در گردش کار دسته‌بندی می‌شوند.</p>
            </div>
            <Table
              empty={data.assignments_by_staff.length === 0}
              headers={["مسئول", "تخصیص جدید", "تکمیل‌شده", "عقب‌افتادهٔ فعلی", "میانگین تکمیل"]}
            >
              {data.assignments_by_staff.map((item) => (
                <tr key={item.user_id}>
                  <td>{item.display_name}</td>
                  <td>{number(item.assignments_created)}</td>
                  <td>{number(item.assignments_completed_in_window)}</td>
                  <td>{number(item.assignments_overdue_now)}</td>
                  <td>{hours(item.average_completion_hours)}</td>
                </tr>
              ))}
            </Table>
          </section>

          <section className="newsroom-panel">
            <div className="performance-section-heading">
              <h2>عملکرد عامل‌های هوشمند</h2>
              <p>هزینه و توکن از رکوردهای مصرف مرتبط با شناسهٔ هم‌بستگی task به دست می‌آیند.</p>
            </div>
            <div className="performance-kpi-grid">
              <KPI label="Taskهای کل" value={number(ai?.tasks_total)} />
              <KPI label="تکمیل‌شده" value={number(ai?.tasks_completed)} />
              <KPI label="ناموفق" value={number(ai?.tasks_failed)} />
              <KPI label="لغوشده" value={number(ai?.tasks_cancelled)} />
              <KPI label="موفقیت task" value={percent(ai?.task_success_rate)} />
              <KPI label="نیازمند بازبینی انسانی" value={number(ai?.tasks_requiring_human_review)} />
              <KPI label="تلاش‌های Provider" value={number(ai?.provider_attempts)} />
              <KPI label="Latency میانگین" value={ai?.average_latency_ms == null ? "—" : number(ai.average_latency_ms, 0) + " ms"} />
              <KPI label="توکن ورودی" value={number(ai?.input_tokens)} />
              <KPI label="توکن خروجی" value={number(ai?.output_tokens)} />
              <KPI label="هزینهٔ تخمینی" value={money(ai?.estimated_cost_usd)} />
              <KPI label="میانگین تلاش به ازای task" value={number(ai?.average_attempts_per_task, 2)} />
            </div>
            <div className="performance-section-heading" style={{ marginTop: 18 }}>
              <h2>تفکیک بر اساس Agent</h2>
            </div>
            <Table
              empty={ai?.by_agent.length === 0}
              headers={["Agent", "کل", "تکمیل", "ناموفق", "لغوشده", "موفقیت", "تلاش میانگین", "بازبینی انسانی", "Provider", "توکن ورودی", "توکن خروجی", "هزینه USD", "Latency"]}
            >
              {(ai?.by_agent ?? []).map((item) => (
                <tr key={item.agent_slug}>
                  <td>{item.display_name}</td>
                  <td>{number(item.tasks_total)}</td>
                  <td>{number(item.tasks_completed)}</td>
                  <td>{number(item.tasks_failed)}</td>
                  <td>{number(item.tasks_cancelled)}</td>
                  <td>{percent(item.success_rate)}</td>
                  <td>{number(item.average_attempts, 2)}</td>
                  <td>{number(item.tasks_requiring_human_review)}</td>
                  <td>{number(item.provider_attempts)}</td>
                  <td>{number(item.input_tokens)}</td>
                  <td>{number(item.output_tokens)}</td>
                  <td>{money(item.estimated_cost_usd)}</td>
                  <td>{item.average_latency_ms == null ? "—" : number(item.average_latency_ms, 0) + " ms"}</td>
                </tr>
              ))}
            </Table>

            <div className="performance-section-heading" style={{ marginTop: 18 }}>
              <h2>تفکیک بر اساس نوع وظیفهٔ AI</h2>
            </div>
            <Table
              empty={ai?.by_task_type.length === 0}
              headers={["نوع وظیفه", "تلاش Provider", "موفق", "ناموفق", "توکن ورودی", "توکن خروجی", "هزینه USD", "Latency"]}
            >
              {(ai?.by_task_type ?? []).map((item) => (
                <tr key={item.task_type}>
                  <td>{item.task_type}</td>
                  <td>{number(item.provider_attempts)}</td>
                  <td>{number(item.successful_attempts)}</td>
                  <td>{number(item.failed_attempts)}</td>
                  <td>{number(item.input_tokens)}</td>
                  <td>{number(item.output_tokens)}</td>
                  <td>{money(item.estimated_cost_usd)}</td>
                  <td>{item.average_latency_ms == null ? "—" : number(item.average_latency_ms, 0) + " ms"}</td>
                </tr>
              ))}
            </Table>
          </section>

          <aside className="performance-definition-note">
            **محدوده و تفسیر:** «نرخ اصلاح» تعداد خبرهای یکتای دارای رویداد اصلاحیهٔ منتشرشده را نسبت به خبرهای منتشرشدهٔ این بازه نشان می‌دهد؛ این شاخص به‌تنهایی معیار کیفیت نیست. «انتشار به‌موقع» فقط خبرهای منتشرشده با زمان‌بندی ثبت‌شده را می‌سنجد. «عقب‌افتادگی» وضعیت فعلی تخصیص‌های فعال با سررسید گذشته است. هزینهٔ AI تخمینی و بر اساس قیمت/مصرف ثبت‌شدهٔ Provider است؛ هزینهٔ مالی نهایی ممکن است متفاوت باشد. نبود مقدار به‌شکل خط تیره نمایش داده می‌شود و به معنی صفر نیست.
          </aside>
        </>
      )}
    </main>
  );
}
