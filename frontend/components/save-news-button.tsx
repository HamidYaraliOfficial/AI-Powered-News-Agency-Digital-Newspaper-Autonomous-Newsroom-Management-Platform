"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  getSavedNewsStatus,
  refreshAccessToken,
  saveNews,
  unsaveNews,
} from "@/lib/api";

export function SaveNewsButton({ slug }: { slug: string }) {
  const [authenticated, setAuthenticated] = useState(false);
  const [checking, setChecking] = useState(true);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    refreshAccessToken()
      .then(async () => {
        if (!active) return;
        setAuthenticated(true);
        const status = await getSavedNewsStatus(slug);
        if (active) setSaved(status.saved);
      })
      .catch(() => {
        if (active) setAuthenticated(false);
      })
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  async function toggleSaved() {
    if (!authenticated || busy) return;
    setBusy(true);
    setMessage("");
    try {
      const result = saved ? await unsaveNews(slug) : await saveNews(slug);
      setSaved(result.saved);
      setMessage(result.message);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setAuthenticated(false);
        setMessage("نشست شما پایان یافته است؛ دوباره وارد شوید.");
      } else {
        setMessage(error instanceof ApiError ? error.message : "ذخیرهٔ خبر انجام نشد.");
      }
    } finally {
      setBusy(false);
    }
  }

  if (checking) {
    return <span className="save-news-muted">وضعیت نشانک...</span>;
  }

  if (!authenticated) {
    return (
      <div className="save-news-control">
        <a className="save-news-login" href={"/login?next=" + encodeURIComponent("/news/" + slug)}>
          ورود برای ذخیرهٔ خبر
        </a>
      </div>
    );
  }

  return (
    <div className="save-news-control">
      <button
        type="button"
        className={saved ? "save-news-button saved" : "save-news-button"}
        onClick={() => void toggleSaved()}
        disabled={busy}
        aria-pressed={saved}
      >
        {busy ? "در حال ثبت..." : saved ? "★ ذخیره‌شده" : "☆ ذخیره برای مطالعه"}
      </button>
      {message && <small role="status">{message}</small>}
    </div>
  );
}
