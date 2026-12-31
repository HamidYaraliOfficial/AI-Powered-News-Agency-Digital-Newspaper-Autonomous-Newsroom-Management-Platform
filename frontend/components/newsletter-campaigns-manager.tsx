"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  ApiError,
  NewsletterCampaign,
  NewsletterCampaignDelivery,
  cancelNewsletterCampaign,
  createNewsletterCampaign,
  getNewsletterCampaignDeliveries,
  getNewsletterCampaigns,
  resolveNewsletterCampaignDelivery,
  scheduleNewsletterCampaign,
} from "@/lib/api";

const STATUS: Record<NewsletterCampaign["status"], string> = {
  draft: "پیش‌نویس",
  scheduled: "زمان‌بندی‌شده",
  sending: "در صف ارسال",
  sent: "ارسال‌شده",
  failed: "دارای خطای ارسال",
  needs_review: "نیازمند بررسی مدیر",
  cancelled: "لغوشده",
};

function date(value: string | null) {
  return value ? new Date(value).toLocaleString("fa-IR") : "—";
}

export function NewsletterCampaignsManager() {
  const [campaigns, setCampaigns] = useState<NewsletterCampaign[]>([]);
  const [scheduleAt, setScheduleAt] = useState("");
  const [articleSlugs, setArticleSlugs] = useState("");
  const [campaignType, setCampaignType] = useState<NewsletterCampaign["campaign_type"]>("daily_digest");
  const [cadence, setCadence] = useState<NewsletterCampaign["cadence"]>("once");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [expandedCampaignId, setExpandedCampaignId] = useState<string | null>(null);
  const [deliveriesByCampaign, setDeliveriesByCampaign] = useState<Record<string, NewsletterCampaignDelivery[]>>({});
  const [resolutionReasons, setResolutionReasons] = useState<Record<string, string>>({});
  const [reviewBusy, setReviewBusy] = useState(false);

  const load = useCallback(async () => {
    setCampaigns(await getNewsletterCampaigns());
  }, []);

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        const rows = await getNewsletterCampaigns();
        if (active) setCampaigns(rows);
      } catch (reason) {
        if (active) setError(reason instanceof ApiError ? reason.message : "بارگذاری کمپین‌ها ناموفق بود.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, []);

  async function createCampaign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const slugs = articleSlugs.split(/[\s,،]+/).map((value) => value.trim()).filter(Boolean);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const campaign = await createNewsletterCampaign({
        name: String(form.get("name") ?? "").trim(),
        subject: String(form.get("subject") ?? "").trim(),
        introduction: String(form.get("introduction") ?? "").trim(),
        campaign_type: campaignType,
        cadence,
        article_slugs: slugs,
      });
      if (scheduleAt) {
        await scheduleNewsletterCampaign(campaign.id, new Date(scheduleAt).toISOString());
        setNotice("کمپین ساخته و برای زمان انتخابی زمان‌بندی شد.");
      } else {
        setNotice("کمپین به‌صورت پیش‌نویس ذخیره شد؛ برای ارسال باید زمان‌بندی شود.");
      }
      formElement.reset();
      setArticleSlugs("");
      await load();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ساخت یا زمان‌بندی کمپین انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function schedule(campaign: NewsletterCampaign) {
    if (!scheduleAt) {
      setError("برای زمان‌بندی این کمپین، تاریخ و ساعت را انتخاب کنید.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await scheduleNewsletterCampaign(campaign.id, new Date(scheduleAt).toISOString());
      await load();
      setNotice("کمپین زمان‌بندی شد.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "زمان‌بندی کمپین ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  async function cancel(campaign: NewsletterCampaign) {
    setBusy(true);
    setError("");
    try {
      await cancelNewsletterCampaign(campaign.id);
      await load();
      setNotice("کمپین لغو شد.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "لغو کمپین انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function toggleDeliveries(campaign: NewsletterCampaign) {
    if (expandedCampaignId === campaign.id) {
      setExpandedCampaignId(null);
      return;
    }
    setExpandedCampaignId(campaign.id);
    setReviewBusy(true);
    setError("");
    try {
      const rows = await getNewsletterCampaignDeliveries(campaign.id, 100, 0);
      setDeliveriesByCampaign((current) => ({ ...current, [campaign.id]: rows }));
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "دریافت وضعیت تحویل‌های کمپین انجام نشد.");
      setExpandedCampaignId(null);
    } finally {
      setReviewBusy(false);
    }
  }

  async function resolveDelivery(
    campaign: NewsletterCampaign,
    delivery: NewsletterCampaignDelivery,
    decision: "mark_sent" | "confirm_not_sent_retry",
  ) {
    const reason = (resolutionReasons[delivery.id] ?? "").trim();
    if (reason.length < 10) {
      setError("برای تصمیم دربارهٔ تحویل نامعلوم، دلیل حداقل ۱۰ نویسه‌ای ثبت کنید.");
      return;
    }
    if (
      decision === "confirm_not_sent_retry" &&
      !window.confirm("فقط در صورت اطمینان از اینکه گیرنده ایمیل را دریافت نکرده است، Retry را تأیید کنید. ادامه می‌دهید؟")
    ) return;

    setReviewBusy(true);
    setError("");
    setNotice("");
    try {
      await resolveNewsletterCampaignDelivery(campaign.id, delivery.id, decision, reason);
      setResolutionReasons((current) => ({ ...current, [delivery.id]: "" }));
      const [rows] = await Promise.all([
        getNewsletterCampaignDeliveries(campaign.id, 100, 0),
        load(),
      ]);
      setDeliveriesByCampaign((current) => ({ ...current, [campaign.id]: rows }));
      setNotice(
        decision === "mark_sent"
          ? "تحویل با تأیید مدیر به‌عنوان ارسال‌شده ثبت شد."
          : "عدم دریافت توسط مدیر تأیید شد؛ تحویل دوباره در صف Worker قرار گرفت.",
      );
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ثبت تصمیم دربارهٔ تحویل نامعلوم انجام نشد.");
    } finally {
      setReviewBusy(false);
    }
  }

  return (
    <main className="site-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <span className="eyebrow">Newsletter operations</span>
        <h1>مدیریت کمپین‌های خبرنامه</h1>
        <p>فقط مشترکانی که Double Opt-in را تکمیل کرده و وضعیت فعال دارند ایمیل دریافت می‌کنند. کمپین‌ها در صف جداگانه ارسال می‌شوند و لغو اشتراک در تمام ایمیل‌ها ارائه می‌شود.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">New campaign</span><h2>ساخت کمپین</h2></div></div>
        <form className="newsletter-campaign-form" onSubmit={createCampaign}>
          <div className="newsroom-form-grid">
            <label>نام کمپین<input name="name" required minLength={2} maxLength={180} /></label>
            <label>موضوع ایمیل<input name="subject" required minLength={2} maxLength={240} /></label>
            <label>نوع کمپین
              <select value={campaignType} onChange={(event) => setCampaignType(event.target.value as NewsletterCampaign["campaign_type"])}>
                <option value="daily_digest">خلاصهٔ روزانهٔ خبرهای منتشرشده</option>
                <option value="selected_stories">خبرهای منتخب سردبیر</option>
                <option value="custom">متن سفارشی</option>
              </select>
            </label>
            <label>تناوب
              <select value={cadence} onChange={(event) => setCadence(event.target.value as NewsletterCampaign["cadence"])}>
                <option value="once">یک‌بار</option><option value="daily">تکرار روزانه</option>
              </select>
            </label>
            <label>زمان ارسال (منطقهٔ زمانی مرورگر)
              <input type="datetime-local" value={scheduleAt} onChange={(event) => setScheduleAt(event.target.value)} />
            </label>
            <label>Slug خبرهای منتخب (با فاصله یا کاما جدا کنید)
              <input value={articleSlugs} onChange={(event) => setArticleSlugs(event.target.value)} dir="ltr"
                placeholder="story-one, story-two" disabled={campaignType !== "selected_stories"} />
            </label>
          </div>
          <label>مقدمهٔ ایمیل<textarea name="introduction" rows={4} required minLength={2} maxLength={10000} /></label>
          <p className="tip-privacy-note">خلاصهٔ روزانه از نسخهٔ عمومی فعلی خبرهای منتشرشده ساخته می‌شود؛ پیش‌نویس‌ها یا نسخه‌های تأییدنشده وارد کمپین نمی‌شوند.</p>
          <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال ذخیره..." : "ساخت کمپین"}</button>
        </form>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Campaign history</span><h2>کمپین‌ها</h2></div></div>
        {loading ? <p className="news-empty">در حال بارگذاری...</p> : campaigns.length === 0 ? <p className="news-empty">کمپینی ثبت نشده است.</p> : (
          <div className="newsletter-campaign-list">
            {campaigns.map((campaign) => (
              <article className="newsletter-campaign-card" key={campaign.id}>
                <div className="newsletter-campaign-heading">
                  <div><strong>{campaign.name}</strong><small>{campaign.subject}</small></div>
                  <span className={"newsletter-campaign-status campaign-" + campaign.status}>{STATUS[campaign.status]}</span>
                </div>
                <p>{campaign.introduction}</p>
                <small>گیرندگان: {campaign.recipient_count.toLocaleString("fa-IR")} · موفق: {campaign.sent_count.toLocaleString("fa-IR")} · خطای نهایی: {campaign.failed_count.toLocaleString("fa-IR")}</small>
                {campaign.delivery_unknown_count > 0 && (
                  <strong className="newsletter-unknown-count">
                    {campaign.delivery_unknown_count.toLocaleString("fa-IR")} تحویل با نتیجهٔ نامعلوم؛ ارسال مجدد خودکار متوقف شده است.
                  </strong>
                )}
                <small>برنامه: {campaign.cadence === "daily" ? "روزانه" : "یک‌بار"} · زمان بعدی: {date(campaign.next_run_at)}</small>
                <div className="newsletter-campaign-actions">
                  {["draft", "failed"].includes(campaign.status) && (
                    <button type="button" disabled={busy || !scheduleAt} onClick={() => void schedule(campaign)}>زمان‌بندی با تاریخ انتخاب‌شده</button>
                  )}
                  {["draft", "scheduled"].includes(campaign.status) && (
                    <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void cancel(campaign)}>لغو</button>
                  )}
                  {campaign.delivery_unknown_count > 0 && (
                    <button type="button" className="session-revoke-button" disabled={reviewBusy}
                      onClick={() => void toggleDeliveries(campaign)}>
                      {expandedCampaignId === campaign.id ? "بستن بررسی تحویل" : "بررسی تحویل‌های نامعلوم"}
                    </button>
                  )}
                </div>
                {expandedCampaignId === campaign.id && (
                  <div className="newsletter-delivery-review">
                    {reviewBusy && !deliveriesByCampaign[campaign.id] ? (
                      <p className="news-empty">در حال دریافت وضعیت تحویل‌ها...</p>
                    ) : (deliveriesByCampaign[campaign.id] ?? []).filter((item) => item.status === "delivery_unknown").length === 0 ? (
                      <p className="news-empty">تحویل نامعلومی برای بررسی باقی نمانده است.</p>
                    ) : (deliveriesByCampaign[campaign.id] ?? [])
                      .filter((item) => item.status === "delivery_unknown")
                      .map((delivery) => (
                        <div className="newsletter-uncertain-delivery" key={delivery.id}>
                          <strong>نتیجهٔ SMTP نامعلوم</strong>
                          <small dir="ltr">Delivery: {delivery.id}</small>
                          <small>دوره: {delivery.period_key} · تلاش‌ها: {delivery.attempt_count.toLocaleString("fa-IR")}</small>
                          <small>کد خطا: {delivery.last_error_code ?? "—"}</small>
                          <label>دلیل تصمیم مدیر
                            <textarea rows={2} minLength={10} maxLength={500}
                              value={resolutionReasons[delivery.id] ?? ""}
                              onChange={(event) => setResolutionReasons((current) => ({
                                ...current,
                                [delivery.id]: event.target.value,
                              }))}
                              placeholder="مثلاً تأیید از پنل ارائه‌دهنده ایمیل که پیام پذیرفته نشده است..." />
                          </label>
                          <div className="newsletter-campaign-actions">
                            <button type="button" disabled={reviewBusy || (resolutionReasons[delivery.id] ?? "").trim().length < 10}
                              onClick={() => void resolveDelivery(campaign, delivery, "mark_sent")}>
                              ثبت به‌عنوان ارسال‌شده
                            </button>
                            <button type="button" className="session-revoke-button"
                              disabled={reviewBusy || (resolutionReasons[delivery.id] ?? "").trim().length < 10}
                              onClick={() => void resolveDelivery(campaign, delivery, "confirm_not_sent_retry")}>
                              تأیید عدم دریافت و Retry
                            </button>
                          </div>
                        </div>
                      ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
