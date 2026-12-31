"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  SavedNewsItem,
  getSavedNews,
  refreshAccessToken,
  unsaveNews,
} from "@/lib/api";

export function SavedNewsLibrary() {
  const [items, setItems] = useState<SavedNewsItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);
  const [busySlug, setBusySlug] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  async function loadItems() {
    const rows = await getSavedNews();
    setItems(rows);
  }

  useEffect(() => {
    let active = true;
    refreshAccessToken()
      .then(async () => {
        if (!active) return;
        setAuthenticated(true);
        const rows = await getSavedNews();
        if (active) setItems(rows);
      })
      .catch(() => {
        if (active) setAuthenticated(false);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function removeItem(slug: string) {
    setBusySlug(slug);
    setMessage("");
    try {
      await unsaveNews(slug);
      await loadItems();
      setMessage("خبر از فهرست مطالعه حذف شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "حذف نشانک انجام نشد.");
    } finally {
      setBusySlug(null);
    }
  }

  return (
    <main className="saved-news-shell">
      <header className="saved-news-header">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <span className="eyebrow">Personal reading list</span>
        <h1>خبرهای ذخیره‌شده</h1>
        <p>نشانک‌های شما خصوصی هستند و فقط با حساب خودتان نمایش داده می‌شوند.</p>
      </header>

      {loading ? (
        <p className="news-empty">در حال بارگذاری فهرست مطالعه...</p>
      ) : !authenticated ? (
        <section className="newsroom-empty">
          <h2>ورود لازم است</h2>
          <p>برای مشاهدهٔ نشانک‌های شخصی وارد حساب خود شوید.</p>
          <a className="newsroom-primary-link" href="/login">ورود به حساب</a>
        </section>
      ) : (
        <>
          {message && <p className="newsroom-message" role="status">{message}</p>}
          {items.length === 0 ? (
            <section className="newsroom-empty">
              <h2>هنوز خبری ذخیره نکرده‌اید</h2>
              <p>در صفحهٔ هر خبر می‌توانید آن را برای مطالعهٔ بعدی نشانک‌گذاری کنید.</p>
              <a className="newsroom-primary-link" href="/search">جست‌وجوی خبرها</a>
            </section>
          ) : (
            <div className="saved-news-list">
              {items.map((item) => (
                <article className="saved-news-card" key={item.id}>
                  <a href={"/news/" + item.slug}>
                    <span className="eyebrow">
                      {new Date(item.published_at).toLocaleDateString("fa-IR")}
                      {" · نسخهٔ " + item.version_number}
                    </span>
                    <h2>{item.title}</h2>
                    {item.subtitle && <h3>{item.subtitle}</h3>}
                    <p>{item.summary}</p>
                  </a>
                  <div className="saved-news-actions">
                    <small>ذخیره‌شده در {new Date(item.saved_at).toLocaleDateString("fa-IR")}</small>
                    <button
                      type="button"
                      disabled={busySlug === item.slug}
                      onClick={() => void removeItem(item.slug)}
                    >
                      {busySlug === item.slug ? "در حال حذف..." : "حذف از فهرست"}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </main>
  );
}
