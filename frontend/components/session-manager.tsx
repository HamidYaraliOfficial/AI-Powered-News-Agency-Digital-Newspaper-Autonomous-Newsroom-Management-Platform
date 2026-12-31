"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  AuthSession,
  clearInMemoryAccessToken,
  getAuthSessions,
  refreshAccessToken,
  revokeAllAuthSessions,
  revokeAuthSession,
} from "@/lib/api";

export function SessionManager() {
  const [sessions, setSessions] = useState<AuthSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [authenticated, setAuthenticated] = useState(false);

  async function loadSessions() {
    const currentUser = await refreshAccessToken();
    if (!currentUser.is_active) throw new ApiError(401, "Account is inactive");
    setAuthenticated(true);
    setSessions(await getAuthSessions());
  }

  useEffect(() => {
    let active = true;
    loadSessions()
      .catch((error: unknown) => {
        if (active) {
          setAuthenticated(false);
          setMessage(error instanceof ApiError ? error.message : "بازیابی نشست امکان‌پذیر نیست.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function revokeOne(session: AuthSession) {
    setBusy(true);
    setMessage("");
    try {
      await revokeAuthSession(session.id);
      if (session.is_current) {
        clearInMemoryAccessToken();
        setAuthenticated(false);
        setSessions([]);
        setMessage("نشست جاری بسته شد. برای ادامه دوباره وارد شوید.");
      } else {
        setMessage("نشست انتخاب‌شده باطل شد.");
        await loadSessions();
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ابطال نشست انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeAll() {
    setBusy(true);
    setMessage("");
    try {
      await revokeAllAuthSessions();
      clearInMemoryAccessToken();
      setAuthenticated(false);
      setSessions([]);
      setMessage("تمام نشست‌های حساب باطل شدند. برای ادامه دوباره وارد شوید.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "بستن همهٔ نشست‌ها انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="account-security-shell">
      <header className="account-security-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Account security</span>
        <h1>امنیت حساب و نشست‌ها</h1>
        <p>نشست‌های فعال حساب را بررسی کنید و دسترسی دستگاه‌های دیگر را در صورت نیاز باطل کنید.</p>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      {loading ? (
        <p className="news-empty">در حال دریافت نشست‌ها...</p>
      ) : !authenticated ? (
        <section className="newsroom-empty">
          <h2>ورود لازم است</h2>
          <p>برای مشاهده و مدیریت نشست‌ها وارد حساب کاربری شوید.</p>
          <a className="newsroom-primary-link" href="/login">ورود به حساب</a>
        </section>
      ) : (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Active sessions</span><h2>نشست‌های حساب</h2></div>
            <span className="newsroom-count">{sessions.filter((session) => !session.revoked_at && new Date(session.expires_at) > new Date()).length} فعال</span>
          </div>
          {sessions.length === 0 ? (
            <p className="news-empty">نشستی برای این حساب ثبت نشده است.</p>
          ) : (
            <div className="account-session-list">
              {sessions.map((session) => {
                const active = !session.revoked_at && new Date(session.expires_at) > new Date();
                return (
                  <article className="account-session-item" key={session.id}>
                    <div className="account-session-copy">
                      <div className="account-session-title">
                        <strong>{session.is_current ? "نشست جاری" : "نشست دیگر"}</strong>
                        <span className={active ? "session-active" : "session-revoked"}>
                          {active ? "فعال" : "باطل‌شده / منقضی"}
                        </span>
                      </div>
                      <small>ایجاد: {new Date(session.created_at).toLocaleString("fa-IR")}</small>
                      <small>انقضا: {new Date(session.expires_at).toLocaleString("fa-IR")}</small>
                      <code dir="ltr">{session.id}</code>
                    </div>
                    {active && (
                      <button
                        type="button"
                        className="session-revoke-button"
                        disabled={busy}
                        onClick={() => revokeOne(session)}
                      >
                        {busy ? "در حال انجام..." : "ابطال نشست"}
                      </button>
                    )}
                  </article>
                );
              })}
            </div>
          )}
          {sessions.some((session) => !session.revoked_at && new Date(session.expires_at) > new Date()) && (
            <button type="button" className="session-revoke-all" disabled={busy} onClick={revokeAll}>
              بستن تمام نشست‌های حساب
            </button>
          )}
          <p className="tip-privacy-note">ابطال نشست در Backend انجام می‌شود؛ Access Token متصل به نشست باطل‌شده نیز در درخواست‌های بعدی پذیرفته نخواهد شد.</p>
        </section>
      )}
    </main>
  );
}
