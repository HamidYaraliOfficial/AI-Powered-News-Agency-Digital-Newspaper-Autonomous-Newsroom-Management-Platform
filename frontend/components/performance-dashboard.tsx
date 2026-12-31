"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  EditorialPerformanceSummary,
  EditorialPerformanceSnapshotListItem,
  EditorialPerformanceSnapshotComparison,
  comparePerformanceSnapshots,
  createPerformanceSnapshot,
  getPerformanceSnapshot,
  getPerformanceSnapshotCsv,
  getPerformanceSnapshots,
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
  const [snapshots, setSnapshots] = useState<EditorialPerformanceSnapshotListItem[]>([]);
  const [selectedSnapshot, setSelectedSnapshot] = useState<EditorialPerformanceSnapshotListItem | null>(null);
  const [baselineSnapshotId, setBaselineSnapshotId] = useState("");
  const [comparisonSnapshotId, setComparisonSnapshotId] = useState("");
  const [comparisonResult, setComparisonResult] = useState<EditorialPerformanceSnapshotComparison | null>(null);
  const [snapshotBusy, setSnapshotBusy] = useState(false);
  const [snapshotMessage, setSnapshotMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setSelectedSnapshot(null);
    getPerformanceSummary(windowDays)
      .then((result) => {
        if (active) {
          setData(result);
          setSelectedSnapshot(null);
        }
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
  const windowLabel = useMemo(() => {
    const days = selectedSnapshot?.window_days ?? windowDays;
    return days === 7 ? "۷ روز گذشته" : days === 30 ? "۳۰ روز گذشته" : "۹۰ روز گذشته";
  }, [windowDays, selectedSnapshot]);

  useEffect(() => {
    let active = true;
    getPerformanceSnapshots(20)
      .then((items) => {
        if (!active) return;
        setSnapshots(items);
        const firstPair = items.find((baseline) =>
          items.some((candidate) => candidate.id !== baseline.id && candidate.window_days === baseline.window_days),
        );
        if (firstPair) {
          const second = items.find((candidate) =>
            candidate.id !== firstPair.id && candidate.window_days === firstPair.window_days,
          );
          if (second) {
            setBaselineSnapshotId(firstPair.id);
            setComparisonSnapshotId(second.id);
          }
        }
      })
      .catch((reason: unknown) => {
        if (active) setSnapshotMessage(
          reason instanceof ApiError ? reason.message : "دریافت تاریخچهٔ Snapshotها انجام نشد.",
        );
      });
    return () => { active = false; };
  }, []);

  async function saveSnapshot() {
    setSnapshotBusy(true);
    setSnapshotMessage("");
    try {
      const snapshot = await createPerformanceSnapshot(windowDays);
      setSnapshots((current) => [
        {
          id: snapshot.id,
          window_days: snapshot.window_days,
          window_start: snapshot.window_start,
          generated_at: snapshot.generated_at,
          created_by_user_id: snapshot.created_by_user_id,
          metrics_digest: snapshot.metrics_digest,
          created_at: snapshot.created_at,
        },
        ...current.filter((item) => item.id !== snapshot.id),
      ].slice(0, 20));
      setComparisonResult(null);
      setSelectedSnapshot({
        id: snapshot.id,
        window_days: snapshot.window_days,
        window_start: snapshot.window_start,
        generated_at: snapshot.generated_at,
        created_by_user_id: snapshot.created_by_user_id,
        metrics_digest: snapshot.metrics_digest,
        created_at: snapshot.created_at,
      });
      setData(snapshot.metrics);
      setSnapshotMessage("نسخهٔ تاریخی گزارش با موفقیت ذخیره و قفل شد.");
    } catch (reason) {
      setSnapshotMessage(
        reason instanceof ApiError ? reason.message : "ذخیرهٔ Snapshot گزارش انجام نشد.",
      );
    } finally {
      setSnapshotBusy(false);
    }
  }

  async function openSnapshot(item: EditorialPerformanceSnapshotListItem) {
    setSnapshotBusy(true);
    setSnapshotMessage("");
    try {
      const snapshot = await getPerformanceSnapshot(item.id);
      setData(snapshot.metrics);
      setSelectedSnapshot(item);
      setError("");
    } catch (reason) {
      setSnapshotMessage(
        reason instanceof ApiError ? reason.message : "بازیابی Snapshot گزارش انجام نشد.",
      );
    } finally {
      setSnapshotBusy(false);
    }
  }

  async function downloadSelectedSnapshotCsv() {
    if (!selectedSnapshot) return;
    setSnapshotBusy(true);
    setSnapshotMessage("");
    try {
      const csv = await getPerformanceSnapshotCsv(selectedSnapshot.id);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "editorial-performance-" + selectedSnapshot.id + ".csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setSnapshotMessage("خروجی CSV نسخهٔ تاریخی آماده شد.");
    } catch (reason) {
      setSnapshotMessage(reason instanceof ApiError ? reason.message : "خروجی CSV تهیه نشد.");
    } finally {
      setSnapshotBusy(false);
    }
  }

  async function runSnapshotComparison() {
    if (!baselineSnapshotId || !comparisonSnapshotId || baselineSnapshotId === comparisonSnapshotId) {
      setSnapshotMessage("برای مقایسه، دو نسخهٔ متفاوت را انتخاب کنید.");
      return;
    }
    const baseline = snapshots.find((item) => item.id === baselineSnapshotId);
    const comparison = snapshots.find((item) => item.id === comparisonSnapshotId);
    if (!baseline || !comparison || baseline.window_days !== comparison.window_days) {
      setSnapshotMessage("فقط Snapshotهای دارای بازهٔ یکسان قابل مقایسه‌اند.");
      return;
    }
    setSnapshotBusy(true);
    setSnapshotMessage("");
    setComparisonResult(null);
    try {
      const result = await comparePerformanceSnapshots(baselineSnapshotId, comparisonSnapshotId);
      setComparisonResult(result);
    } catch (reason) {
      setSnapshotMessage(reason instanceof ApiError ? reason.message : "مقایسهٔ Snapshotها انجام نشد.");
    } finally {
      setSnapshotBusy(false);
    }
  }

  async function returnToLiveReport() {
    setLoading(true);
    setError("");
    setSnapshotMessage("");
    try {
      const report = await getPerformanceSummary(windowDays);
      setData(report);
      setSelectedSnapshot(null);
    } catch (reason) {
      setError(
        reason instanceof ApiError ? reason.message : "بازگشت به گزارش زنده انجام نشد.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="site-shell performance-dashboard">
      <header className="browser-header performance-header">
        <div>
          <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
          <span className="eyebrow">Editorial intelligence · Management reporting</span>
          <h1>داشبورد عملکرد تحریریه و عامل‌های AI</h1>
          <p>گزارش عملیاتی از تولید و انتشار، اصلاحات، چرخهٔ تخصیص، و مصرف واقعی عامل‌های هوشمند.</p>
        </div>
        <div className="performance-header-actions">
          <label className="performance-period">
            بازهٔ گزارش
            <select value={windowDays} onChange={(event) => setWindowDays(Number(event.target.value) as WindowDays)}>
              <option value={7}>۷ روز گذشته</option>
              <option value={30}>۳۰ روز گذشته</option>
              <option value={90}>۹۰ روز گذشته</option>
            </select>
          </label>
          <button type="button" className="newsroom-primary-button" disabled={loading || snapshotBusy || !data}
            onClick={() => void (selectedSnapshot ? returnToLiveReport() : saveSnapshot())}>
            {snapshotBusy ? "در حال پردازش..." : selectedSnapshot ? "بازگشت به گزارش زنده" : "ثبت نسخهٔ تاریخی"}
          </button>
        </div>
      </header>

      {snapshotMessage && <p className="tip-privacy-note" role="status">{snapshotMessage}</p>}
      <section className="newsroom-panel performance-snapshots-panel">
        <div className="performance-section-heading">
          <h2>نسخه‌های تاریخی گزارش</h2>
          <p>Snapshotها تغییرناپذیرند؛ داده‌های زنده یا اصلاحات بعدی، گزارش ذخیره‌شده را بازنویسی نمی‌کنند.</p>
        </div>
        {snapshots.length === 0 ? (
          <p className="performance-empty">هنوز Snapshotی ثبت نشده است.</p>
        ) : (
          <div className="performance-snapshot-list">
            {snapshots.map((item) => (
              <button
                type="button"
                key={item.id}
                className={selectedSnapshot?.id === item.id ? "performance-snapshot-item is-selected" : "performance-snapshot-item"}
                disabled={snapshotBusy}
                onClick={() => void openSnapshot(item)}
              >
                <span>{item.window_days} روزه · {date(item.generated_at)}</span>
                <small>ذخیره: {date(item.created_at)}</small>
                <small dir="ltr">SHA-256: {item.metrics_digest.slice(0, 16)}…</small>
                {selectedSnapshot?.id === item.id && <strong>در حال نمایش</strong>}
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="newsroom-panel performance-snapshots-panel">
        <div className="performance-section-heading">
          <h2>مقایسهٔ دو نسخهٔ تاریخی</h2>
          <p>فقط KPIهای عددی با بازهٔ یکسان مقایسه می‌شوند. درصد تغییر برای مقدار پایهٔ صفر تعریف نمی‌شود.</p>
        </div>
        <div className="performance-header-actions">
          <label className="performance-period">
            نسخهٔ مبنا
            <select value={baselineSnapshotId} onChange={(event) => {
              const nextBaselineId = event.target.value;
              setBaselineSnapshotId(nextBaselineId);
              setComparisonResult(null);
              const nextBaseline = snapshots.find((item) => item.id === nextBaselineId);
              if (nextBaseline && !snapshots.some((item) =>
                item.id === comparisonSnapshotId && item.id !== nextBaseline.id && item.window_days === nextBaseline.window_days
              )) {
                const replacement = snapshots.find((item) => item.id !== nextBaseline.id && item.window_days === nextBaseline.window_days);
                setComparisonSnapshotId(replacement?.id ?? "");
              }
            }}>
              <option value="">انتخاب نسخهٔ مبنا</option>
              {snapshots.map((item) => (
                <option key={item.id} value={item.id}>{item.window_days} روزه · {date(item.generated_at)}</option>
              ))}
            </select>
          </label>
          <label className="performance-period">
            نسخهٔ مقایسه
            <select value={comparisonSnapshotId} onChange={(event) => {
              setComparisonSnapshotId(event.target.value);
              setComparisonResult(null);
            }}>
              <option value="">انتخاب نسخهٔ دوم</option>
              {snapshots
                .filter((item) => {
                  const baseline = snapshots.find((candidate) => candidate.id === baselineSnapshotId);
                  return baseline && item.id !== baseline.id && item.window_days === baseline.window_days;
                })
                .map((item) => (
                  <option key={item.id} value={item.id}>{item.window_days} روزه · {date(item.generated_at)}</option>
                ))}
            </select>
          </label>
          <button type="button" className="newsroom-primary-button"
            disabled={snapshotBusy || !baselineSnapshotId || !comparisonSnapshotId || baselineSnapshotId === comparisonSnapshotId}
            onClick={() => void runSnapshotComparison()}>
            مقایسهٔ KPIها
          </button>
        </div>
        {comparisonResult && (
          <div className="performance-comparison-result">
            <p className="tip-privacy-note">
              مبنا: {date(comparisonResult.baseline.generated_at)} · مقایسه: {date(comparisonResult.comparison.generated_at)}
              · بازهٔ هر دو: {comparisonResult.baseline.window_days} روز
            </p>
            <div className="performance-table-wrap">
              <table className="performance-table">
                <thead>
                  <tr>
                    <th>شاخص</th>
                    <th>مبنا</th>
                    <th>نسخهٔ جدید</th>
                    <th>اختلاف</th>
                    <th>درصد تغییر</th>
                  </tr>
                </thead>
                <tbody>
                  {comparisonResult.metrics.map((metric) => (
                    <tr key={metric.metric}>
                      <td dir="ltr">{metric.metric}</td>
                      <td>{number(metric.baseline_value, 2)}</td>
                      <td>{number(metric.comparison_value, 2)}</td>
                      <td>{number(metric.absolute_change, 2)}</td>
                      <td>{metric.percent_change === null ? "—" : percent(metric.percent_change)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {selectedSnapshot && (
        <div className="performance-definition-note performance-selected-snapshot">
          <p>
            در حال مشاهدهٔ Snapshot ثابت {selectedSnapshot.id}؛ زمان تولید اصلی: {date(selectedSnapshot.generated_at)}.
            تغییر بازهٔ گزارش، شما را به داده‌های زنده بازمی‌گرداند.
          </p>
          <button type="button" className="session-revoke-button" disabled={snapshotBusy}
            onClick={() => void downloadSelectedSnapshotCsv()}>
            دریافت CSV تأییدشده
          </button>
        </div>
      )}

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
