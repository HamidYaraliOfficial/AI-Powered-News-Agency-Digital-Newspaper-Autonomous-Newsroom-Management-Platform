"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  UserNotification,
  getMyNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  refreshAccessToken,
} from "@/lib/api";

function formatDate(value: string): string {
  return new Date(value).toLocaleString("fa-IR");
}

export function NotificationsInbox() {
  const [items, setItems] = useState<UserNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState(false);

  async function reload() {
    const result = await getMyNotifications(unreadOnly, 100, 0);
    setItems(result.items);
    setUnreadCount(result.unread_count);
  }

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        await refreshAccessToken();
        const result = await getMyNotifications(false, 100, 0);
        if (!active) return;
        setItems(result.items);
        setUnreadCount(result.unread_count);
      } catch (reason) {
        if (active) {
          setError(true);
          setMessage(
            reason instanceof ApiError && reason.status === 401
              ? "برای دیدن اعلان‌ها ابتدا وارد حساب کاربری شوید."
              : reason instanceof ApiError
                ? reason.message
                : "دریافت اعلان‌ها ناموفق بود.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!loading) void reload().catch(() => undefined);
  }, [unreadOnly]);

  async function markRead(notification: UserNotification) {
    if (notification.is_read) return;
    setBusy(true);
    setMessage("");
    try {
      await markNotificationRead(notification.id);
      setItems((current) => current.map((item) =>
        item.id === notification.id ? { ...item, is_read: true, read_at: new Date().toISOString() } : item,
      ));
      setUnreadCount((current) => Math.max(0, current - 1));
    } catch (reason) {
      setMessage(reason instanceof ApiError ? reason.message : "تغییر وضعیت اعلان ممکن نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function markAllRead() {
    if (unreadCount === 0) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await markAllNotificationsRead();
      setItems((current) => current.map((item) => ({ ...item, is_read: true, read_at: item.read_at ?? new Date().toISOString() })));
      setUnreadCount(0);
      setMessage(result.updated_count + " اعلان خوانده‌شده علامت خورد.");
    } catch (reason) {
      setMessage(reason instanceof ApiError ? reason.message : "علامت‌گذاری اعلان‌ها انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="site-shell notifications-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای کار</a>
        <span className="eyebrow">Private notifications</span>
        <h1>اعلان‌های من</h1>
        <p>اعلان‌های مرتبط با وظایف و فعالیت‌های تحریریه فقط برای حساب دریافت‌کننده قابل مشاهده‌اند.</p>
      </header>

      {message && <p className={error ? "news-error" : "newsroom-feedback"} role="status">{message}</p>}

      <section className="newsroom-panel notifications-panel">
        <div className="newsroom-panel-heading">
          <div>
            <span className="eyebrow">Inbox</span>
            <h2>پیام‌های تحریریه</h2>
            <small>{unreadCount.toLocaleString("fa-IR")} اعلان خوانده‌نشده</small>
          </div>
          <div className="notification-actions">
            <select value={unreadOnly ? "unread" : "all"} onChange={(event) => setUnreadOnly(event.target.value === "unread")}>
              <option value="all">همهٔ اعلان‌ها</option>
              <option value="unread">فقط خوانده‌نشده‌ها</option>
            </select>
            <button type="button" disabled={busy || unreadCount === 0} onClick={() => void markAllRead()}>
              خواندن همه
            </button>
          </div>
        </div>

        {loading ? (
          <p className="news-empty">در حال دریافت اعلان‌ها...</p>
        ) : items.length === 0 ? (
          <p className="news-empty">اعلانی برای نمایش وجود ندارد.</p>
        ) : (
          <div className="notification-list">
            {items.map((item) => (
              <article className={item.is_read ? "notification-card read" : "notification-card unread"} key={item.id}>
                <div className="notification-card-main">
                  <div className="notification-card-heading">
                    <strong>{item.title}</strong>
                    {!item.is_read && <span className="notification-unread-dot">جدید</span>}
                  </div>
                  <p>{item.message}</p>
                  <small>
                    {item.actor_email ? "از طرف " + item.actor_email + " · " : ""}
                    {formatDate(item.created_at)}
                  </small>
                </div>
                <div className="notification-card-actions">
                  <a href={item.action_url}>
                    {item.resource_type === "news_assignment"
                      ? "مشاهدهٔ وظیفه"
                      : item.resource_type === "news_comment"
                        ? "مشاهدهٔ دیدگاه‌های من"
                        : item.resource_type === "news_comment_block"
                          ? "مشاهدهٔ وضعیت حساب دیدگاه"
                          : item.resource_type === "staff_message_thread"
                            ? "بازکردن گفت‌وگوی تحریریه"
                            : "مشاهده"}
                  </a>
                  {!item.is_read && (
                    <button type="button" disabled={busy} onClick={() => void markRead(item)}>
                      خوانده شد
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
      <footer className="site-footer">
        <a className="footer-brand" href="/">دیدبان.</a>
        <p>اعلان‌های حساب کاربری و تحریریه.</p>
      </footer>
    </main>
  );
}
