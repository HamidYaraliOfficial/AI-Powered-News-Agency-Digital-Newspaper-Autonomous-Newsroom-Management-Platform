"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  ApiError,
  StaffDirectoryCandidate,
  StaffMessageItem,
  StaffMessageThread,
  createStaffMessageThread,
  getStaffDirectory,
  getStaffMessageThreads,
  getStaffMessages,
  getStaffMessageThreadMembers,
  sendStaffMessage,
} from "@/lib/api";

function formatDate(value: string) {
  return new Date(value).toLocaleString("fa-IR");
}

export function StaffMessagingWorkspace() {
  const [threads, setThreads] = useState<StaffMessageThread[]>([]);
  const [staff, setStaff] = useState<StaffDirectoryCandidate[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<StaffMessageItem[]>([]);
  const [threadMembers, setThreadMembers] = useState<StaffDirectoryCandidate[]>([]);
  const [memberId, setMemberId] = useState("");
  const [articleSlug, setArticleSlug] = useState("");
  const [threadTitle, setThreadTitle] = useState("");
  const [body, setBody] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadThreads = useCallback(async () => {
    const result = await getStaffMessageThreads();
    setThreads(result);
    setSelectedId((current) => current && result.some((item) => item.id === current)
      ? current
      : result[0]?.id ?? null);
  }, []);

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        const [directory] = await Promise.all([getStaffDirectory(), loadThreads()]);
        if (active) setStaff(directory);
      } catch (reason) {
        if (active) setError(reason instanceof ApiError
          ? reason.message
          : "اتصال به پیام‌رسان تحریریه ناموفق بود.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, [loadThreads]);

  useEffect(() => {
    let active = true;
    async function loadMessages() {
      if (!selectedId) {
        setMessages([]);
        setThreadMembers([]);
        return;
      }
      try {
        const [result, members] = await Promise.all([
          getStaffMessages(selectedId),
          getStaffMessageThreadMembers(selectedId),
        ]);
        if (active) {
          setMessages(result);
          setThreadMembers(members);
          void loadThreads();
        }
      } catch (reason) {
        if (active) setError(reason instanceof ApiError
          ? reason.message
          : "دریافت پیام‌های این گفت‌وگو ناموفق بود.");
      }
    }
    void loadMessages();
    return () => { active = false; };
  }, [selectedId, loadThreads]);

  async function createThread(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!memberId) {
      setError("ابتدا یکی از اعضای تحریریه را انتخاب کنید.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const thread = await createStaffMessageThread({
        member_user_ids: [memberId],
        article_slug: articleSlug.trim() || null,
        title: threadTitle.trim() || null,
      });
      setSelectedId(thread.id);
      setMemberId("");
      setArticleSlug("");
      setThreadTitle("");
      await loadThreads();
      setNotice("گفت‌وگو ساخته شد؛ فقط اعضای آن می‌توانند پیام‌ها را مشاهده کنند.");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ایجاد گفت‌وگو ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  function insertMention(candidate: StaffDirectoryCandidate) {
    const token = "@" + candidate.email;
    setBody((current) => {
      if (current.toLocaleLowerCase().includes(token.toLocaleLowerCase())) return current;
      return current.trimEnd() + (current.trim() ? " " : "") + token + " ";
    });
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !body.trim()) return;
    setBusy(true);
    setError("");
    try {
      await sendStaffMessage(selectedId, body.trim());
      setBody("");
      setMessages(await getStaffMessages(selectedId));
      await loadThreads();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "ارسال پیام ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  const selected = threads.find((item) => item.id === selectedId) ?? null;

  return (
    <main className="site-shell">
      <header className="browser-header">
        <a className="auth-back" href="/newsroom">← بازگشت به فضای تحریریه</a>
        <span className="eyebrow">Internal newsroom messaging</span>
        <h1>پیام‌رسان داخلی تحریریه</h1>
        <p>گفت‌وگوها فقط برای اعضای ثبت‌شده قابل مشاهده‌اند. هر پیام به یک گفت‌وگوی مشخص تعلق دارد و دسترسی در Backend کنترل می‌شود.</p>
      </header>

      {error && <p className="news-error" role="alert">{error}</p>}
      {notice && <p className="newsroom-feedback" role="status">{notice}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">New conversation</span><h2>شروع گفت‌وگوی جدید</h2></div>
        </div>
        <form className="staff-message-create" onSubmit={createThread}>
          <label>عضو تحریریه
            <select value={memberId} onChange={(event) => setMemberId(event.target.value)} required>
              <option value="">انتخاب عضو...</option>
              {staff.map((candidate) => (
                <option key={candidate.id} value={candidate.id}>{candidate.email} · {candidate.role}</option>
              ))}
            </select>
          </label>
          <label>موضوع (اختیاری)<input value={threadTitle} onChange={(event) => setThreadTitle(event.target.value)} maxLength={180} /></label>
          <label>خبر مرتبط (Slug اختیاری)<input value={articleSlug} onChange={(event) => setArticleSlug(event.target.value)} dir="ltr" maxLength={160} /></label>
          <button type="submit" className="newsroom-primary-button" disabled={busy || !memberId}>
            {busy ? "در حال ایجاد..." : "ایجاد گفت‌وگو"}
          </button>
        </form>
      </section>

      <section className="staff-message-layout">
        <aside className="newsroom-panel staff-message-threads">
          <div className="newsroom-panel-heading"><h2>گفت‌وگوهای من</h2></div>
          {loading ? <p className="news-empty">در حال بارگذاری...</p> : threads.length === 0 ? (
            <p className="news-empty">هنوز گفت‌وگویی ندارید.</p>
          ) : threads.map((thread) => (
            <button type="button" key={thread.id}
              className={"staff-message-thread" + (selectedId === thread.id ? " selected" : "")}
              onClick={() => setSelectedId(thread.id)}>
              <span className="staff-message-thread-heading">
                <strong>{thread.title}</strong>
                {thread.unread_count > 0 && <em>{thread.unread_count.toLocaleString("fa-IR")}</em>}
              </span>
              <small>{thread.article_slug ? "خبر: " + thread.article_slug : "گفت‌وگوی مستقیم"} · {thread.member_count} عضو</small>
              <span>{thread.last_message_preview ?? "گفت‌وگو ایجاد شده است."}</span>
            </button>
          ))}
        </aside>

        <section className="newsroom-panel staff-message-conversation">
          {selected ? (
            <>
              <div className="newsroom-panel-heading">
                <div><span className="eyebrow">{selected.article_slug ? "Story discussion" : "Direct conversation"}</span><h2>{selected.title}</h2></div>
                {selected.article_slug && <a href={"/news/" + encodeURIComponent(selected.article_slug)}>مشاهدهٔ خبر</a>}
              </div>
              <div className="staff-message-history" aria-live="polite">
                {messages.length === 0 ? <p className="news-empty">هنوز پیامی در این گفت‌وگو ثبت نشده است.</p> : messages.map((message) => (
                  <article className="staff-message-bubble" key={message.id}>
                    <div><strong>{message.sender_email}</strong><time dateTime={message.created_at}>{formatDate(message.created_at)}</time></div>
                    <p>{message.body}</p>
                  </article>
                ))}
              </div>
              <form className="staff-message-compose" onSubmit={submitMessage}>
                <label htmlFor="staff-message-body">پیام جدید</label>
                <textarea id="staff-message-body" value={body} onChange={(event) => setBody(event.target.value)}
                  rows={3} maxLength={5000} required placeholder="پیام خود را بنویسید..." />
                {threadMembers.length > 0 && (
                  <div className="staff-message-mention-choices" role="group" aria-label="اشاره به اعضای این گفتگو">
                    <span>اشاره به عضو گفتگو:</span>
                    {threadMembers.map((candidate) => (
                      <button
                        type="button"
                        key={candidate.id}
                        disabled={busy}
                        onClick={() => insertMention(candidate)}
                        title={"افزودن @" + candidate.email}
                      >
                        @{candidate.email}
                      </button>
                    ))}
                  </div>
                )}
                <div><small>{body.length.toLocaleString("fa-IR")} / ۵۰۰۰ · برای اعلان mention، همکار را از فهرست بالا انتخاب کنید.</small>
                  <button type="submit" className="newsroom-primary-button" disabled={busy || !body.trim()}>
                    {busy ? "در حال ارسال..." : "ارسال پیام"}
                  </button>
                </div>
              </form>
            </>
          ) : <p className="news-empty">برای مشاهدهٔ پیام‌ها یک گفت‌وگو را انتخاب کنید.</p>}
        </section>
      </section>
    </main>
  );
}
