"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  AIAgentDefinitionDto,
  AIAgentTaskCreatePayload,
  AIAgentTaskDto,
  ApiError,
  ApiUser,
  cancelAIAgentTask,
  createNewsDraft,
  createAIAgentTask,
  executeAIAgentTask,
  retryAIAgentTask,
  getAIAgentTasks,
  getAIAgents,
  getMyRoles,
  refreshAccessToken,
} from "@/lib/api";

function formatNumber(value: number): string {
  return new Intl.NumberFormat("fa-IR").format(value);
}

const TASK_LABELS: Record<string, string> = {
  draft: "پیش‌نویس خبر",
  copy_edit: "ویرایش متن",
  summarize: "خلاصه‌سازی",
  headline_suggestions: "پیشنهاد تیتر",
  claim_extraction: "استخراج ادعا برای بررسی انسانی",
  seo: "فرادادهٔ SEO",
  comment_moderation: "پیشنهاد نظارت بر دیدگاه (نیازمند تصمیم انسانی)",
};

const STATUS_LABELS: Record<string, string> = {
  queued: "در صف اجرا",
  running: "در حال اجرا",
  completed: "تکمیل‌شده — نیازمند بازبینی",
  failed: "ناموفق",
  cancelled: "لغوشده",
};

const AGENT_TASKS: Record<string, AIAgentTaskCreatePayload["task_type"][]> = {
  "reporter-assistant": ["draft"],
  "copy-editor": ["copy_edit"],
  summarizer: ["summarize"],
  "headline-editor": ["headline_suggestions"],
  "claim-extractor": ["claim_extraction"],
  "seo-assistant": ["seo"],
  "comment-moderator": ["comment_moderation"],
};

export function AIAgentWorkspace() {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [agents, setAgents] = useState<AIAgentDefinitionDto[]>([]);
  const [tasks, setTasks] = useState<AIAgentTaskDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [selectedAgent, setSelectedAgent] = useState("");
  const [taskType, setTaskType] = useState<AIAgentTaskCreatePayload["task_type"]>("draft");
  const [content, setContent] = useState("");
  const [instruction, setInstruction] = useState("");
  const [selectedTask, setSelectedTask] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftSlug, setDraftSlug] = useState("");
  const [draftSummary, setDraftSummary] = useState("");
  const [createdDraftId, setCreatedDraftId] = useState<string | null>(null);

  async function loadWorkspace() {
    const [availableAgents, taskRows] = await Promise.all([
      getAIAgents(),
      getAIAgentTasks(),
    ]);
    setAgents(availableAgents);
    setTasks(taskRows);
    if (!selectedAgent && availableAgents[0]) {
      setSelectedAgent(availableAgents[0].slug);
      setTaskType(availableAgents[0].supported_tasks[0] as AIAgentTaskCreatePayload["task_type"]);
    }
  }

  useEffect(() => {
    let active = true;
    refreshAccessToken()
      .then(async (currentUser) => {
        if (!active) return;
        setUser(currentUser);
        const currentRoles = await getMyRoles();
        if (!active) return;
        setRoles(currentRoles);
        await loadWorkspace();
      })
      .catch((error: unknown) => {
        if (active) setMessage(error instanceof ApiError ? error.message : "برای استفاده از agentها وارد حساب شوید.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const availableAgents = agents.filter((agent) => roles.some((role) => agent.allowed_roles.includes(role)));
  const activeAgent = availableAgents.find((agent) => agent.slug === selectedAgent);
  const selectedTaskInfo = tasks.find((task) => task.id === selectedTask) ?? null;

  async function refresh() {
    setBusy(true);
    setMessage("");
    try {
      await loadWorkspace();
      setMessage("فهرست agentها و taskها تازه شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "بروزرسانی فهرست انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const created = await createAIAgentTask({
        agent_slug: selectedAgent,
        task_type: taskType,
        content,
        instruction: instruction || undefined,
      });
      setContent("");
      setInstruction("");
      setSelectedTask(created.id);
      setMessage("Task در صف پایدار ثبت شد؛ با فعال بودن policy و سرویس worker، اجرا خودکار آغاز می‌شود. اگر worker در دسترس نباشد می‌توانید اجرای مستقیم را از دکمهٔ task درخواست کنید.");
      await loadWorkspace();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ایجاد task انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function executeTask(taskId: string) {
    setBusy(true);
    setMessage("");
    try {
      const result = await executeAIAgentTask(taskId);
      setSelectedTask(taskId);
      setMessage(result.status === "completed"
        ? "پیش‌نویس تولید شد؛ برای استفادهٔ تحریریه باید انسانی بررسی شود."
        : "اجرای task با وضعیت " + STATUS_LABELS[result.status] + " پایان یافت.");
      await loadWorkspace();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "اجرای agent انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function cancelTask(taskId: string) {
    setBusy(true);
    setMessage("");
    try {
      await cancelAIAgentTask(taskId);
      setMessage("Task لغو شد.");
      await loadWorkspace();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "لغو task انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function retryTask(taskId: string) {
    setBusy(true);
    setMessage("");
    try {
      const retried = await retryAIAgentTask(taskId);
      setSelectedTask(retried.id);
      setMessage("یک task تازه و مرتبط در صف قرار گرفت؛ سابقهٔ شکست قبلی حفظ شد و خروجی جدید همچنان نیازمند بازبینی انسانی است.");
      await loadWorkspace();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "اجرای مجدد task انجام نشد.");
    } finally {
      setBusy(false);
    }
  }



  async function convertOutputToDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTaskInfo?.output_text) return;
    setBusy(true);
    setMessage("");
    setCreatedDraftId(null);
    try {
      const draft = await createNewsDraft({
        slug: draftSlug,
        title: draftTitle,
        summary: draftSummary,
        body: selectedTaskInfo.output_text,
        edit_note: "AI-assisted draft; requires human source attribution and fact-check review.",
      });
      setCreatedDraftId(draft.id);
      setDraftTitle("");
      setDraftSlug("");
      setDraftSummary("");
      setMessage("پیش‌نویس ذخیره شد؛ پیش از ارسال باید منبع نسخهٔ جاری را ثبت و متن را بازبینی کنید.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "تبدیل خروجی به پیش‌نویس انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function copyOutput() {
    if (!selectedTaskInfo?.output_text) return;
    try {
      await navigator.clipboard.writeText(selectedTaskInfo.output_text);
      setMessage("خروجی در کلیپ‌بورد کپی شد؛ قبل از استفاده، شواهد و ارجاع‌ها را بررسی کنید.");
    } catch {
      setMessage("کپی خودکار ممکن نشد؛ متن را دستی انتخاب و کپی کنید.");
    }
  }

  if (loading) {
    return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری فضای agentها...</p></main>;
  }

  if (!user) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/">← بازگشت</a>
        <section className="newsroom-empty">
          <h1>ورود لازم است</h1>
          <p>{message || "برای استفاده از agentها باید وارد حساب شوید."}</p>
          <a className="newsroom-primary-link" href="/login">ورود به حساب</a>
        </section>
      </main>
    );
  }

  if (availableAgents.length === 0) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/newsroom">← بازگشت به تحریریه</a>
        <section className="newsroom-empty">
          <h1>Agent مجازی برای نقش شما تعریف نشده است</h1>
          <p>دسترسی agentها بر اساس نقش کاربری محدود شده است.</p>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Supervised AI Newsroom</span>
        <h1>فضای کار عامل‌های هوشمند</h1>
        <p>پیش‌نویس، ویرایش و تحلیل کمکی با ثبت task و اجرای صریح کاربر.</p>
        <div className="ai-safety-banner">
          <strong>محدودیت ایمنی</strong>
          <span>Agentها ابزار جست‌وجو، مرور وب یا دسترسی به سوژه‌های محرمانه ندارند. خروجی فقط پیشنهاد/پیش‌نویس است، حقیقت‌سنجی مستقل نیست و هیچ Agent امکان تأیید یا انتشار خبر را ندارد.</span>
        </div>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Agent catalog</span><h2>عامل‌های در دسترس</h2></div>
          <button type="button" disabled={busy} onClick={refresh}>تازه‌سازی</button>
        </div>
        <div className="ai-agent-grid">
          {availableAgents.map((agent) => (
            <button
              type="button"
              className={"ai-agent-card" + (selectedAgent === agent.slug ? " selected" : "")}
              key={agent.id}
              onClick={() => {
                setSelectedAgent(agent.slug);
                setTaskType(agent.supported_tasks[0] as AIAgentTaskCreatePayload["task_type"]);
              }}
            >
              <span className="eyebrow">{agent.slug}</span>
              <strong>{agent.display_name}</strong>
              <span>{agent.description}</span>
              <small>نسخهٔ دستور: {agent.prompt_version} · ابزار مجاز: {agent.allowed_tools.length}</small>
            </button>
          ))}
        </div>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">New task</span><h2>ایجاد مأموریت AI</h2></div>
        </div>
        <form className="ai-form-grid" onSubmit={submitTask}>
          <label>عامل
            <select value={selectedAgent} onChange={(event) => {
              const nextAgent = availableAgents.find((agent) => agent.slug === event.target.value);
              setSelectedAgent(event.target.value);
              if (nextAgent?.supported_tasks[0]) {
                setTaskType(nextAgent.supported_tasks[0] as AIAgentTaskCreatePayload["task_type"]);
              }
            }}>
              {availableAgents.map((agent) => <option value={agent.slug} key={agent.id}>{agent.display_name}</option>)}
            </select>
          </label>
          <label>نوع وظیفه
            <select value={taskType} onChange={(event) => setTaskType(event.target.value as AIAgentTaskCreatePayload["task_type"])}>
              {(activeAgent?.supported_tasks ?? []).map((task) => (
                <option key={task} value={task}>{TASK_LABELS[task] ?? task}</option>
              ))}
            </select>
          </label>
          <label className="full-span">متن/مادهٔ اولیه
            <textarea required minLength={1} maxLength={30000} rows={8} value={content} onChange={(event) => setContent(event.target.value)} placeholder="متن خبر، سند عمومی مجاز یا محتوای ارسالی را وارد کنید..." />
          </label>
          <label className="full-span">دستور تکمیلی (اختیاری)
            <textarea maxLength={2000} rows={3} value={instruction} onChange={(event) => setInstruction(event.target.value)} placeholder="مثلاً لحن بی‌طرف، خلاصه ۳۰۰ کلمه‌ای یا نکات نیازمند بررسی..." />
          </label>
          <div className="full-span ai-safety-banner">
            <strong>از واردکردن اطلاعات هویتی منبع محرمانه یا داده‌های حساس خودداری کنید.</strong>
            <span>Taskها رمزنگاری‌شده ذخیره می‌شوند، اما کلیدها و سیاست‌های نگهداری هنوز بخشی از عملیات production هستند.</span>
          </div>
          <button className="newsroom-primary-button" type="submit" disabled={busy || !activeAgent}>ثبت task در صف</button>
        </form>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Task history</span><h2>مأموریت‌های من</h2></div>
          <span className="newsroom-count">{tasks.length} مورد</span>
        </div>
        {tasks.length === 0 ? <p className="news-empty">هنوز task ثبت نکرده‌اید.</p> : (
          <div className="ai-task-list">
            {tasks.map((task) => (
              <article className={"ai-task-item" + (selectedTask === task.id ? " selected" : "")} key={task.id}>
                <button type="button" className="ai-task-main" onClick={() => setSelectedTask(task.id)}>
                  <span className="eyebrow">{task.agent_slug} · {TASK_LABELS[task.task_type] ?? task.task_type}</span>
                  <strong>{STATUS_LABELS[task.status] ?? task.status}</strong>
                  <small>{new Date(task.created_at).toLocaleString("fa-IR")} · تلاش: {task.attempts}</small>
                  <code dir="ltr">{task.id}</code>
                </button>
                <div className="ai-task-actions">
                  {task.status === "queued" && <button type="button" disabled={busy} onClick={() => void executeTask(task.id)}>اجرای صریح</button>}
                  {task.status === "queued" && <button type="button" disabled={busy} onClick={() => void cancelTask(task.id)}>لغو</button>}
                  {task.status === "failed" && <button type="button" disabled={busy} onClick={() => void retryTask(task.id)}>اجرای مجدد</button>}
                  {task.status === "completed" && <span className="ai-human-review-required">نیازمند بازبینی انسانی</span>}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {selectedTaskInfo && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Task result</span><h2>جزئیات مأموریت</h2></div>
            <span className="newsroom-status status-submitted">{STATUS_LABELS[selectedTaskInfo.status] ?? selectedTaskInfo.status}</span>
          </div>
          <p className="tip-privacy-note">شناسهٔ همبستگی: <code dir="ltr">{selectedTaskInfo.correlation_id}</code> · Digest ورودی: <code dir="ltr">{selectedTaskInfo.input_digest.slice(0, 16)}…</code></p>
          {selectedTaskInfo.retry_of_task_id && <p className="tip-privacy-note">این اجرا، بازاجرای Task قبلی است: <code dir="ltr">{selectedTaskInfo.retry_of_task_id}</code></p>}
          <div className="ai-task-source">
            <strong>محتوای ورودی</strong>
            <p>{selectedTaskInfo.input_text}</p>
          </div>
          {selectedTaskInfo.output_text ? (
            <div className="ai-task-output">
              <div className="newsroom-panel-heading">
                <strong>خروجی Agent — پیش‌نویس غیرنهایی</strong>
                <button type="button" onClick={copyOutput}>کپی خروجی</button>
              </div>
              <p>{selectedTaskInfo.output_text}</p>
              <div className="ai-human-review-required">این خروجی به هیچ خبر یا صفحهٔ عمومی منتشر نشده است. بازبینی خبرنگار، fact-check مستقل و تأیید تحریریه همچنان الزامی است.</div>
            </div>
          ) : (
            <p className="news-empty">هنوز خروجی برای این task ثبت نشده است.</p>
          )}
          {selectedTaskInfo.error_code && <p className="ai-task-error">کد خطا: <code dir="ltr">{selectedTaskInfo.error_code}</code></p>}

          <section className="ai-convert-draft">
            <h3>تبدیل خروجی به پیش‌نویس تحریریه</h3>
            {selectedTaskInfo.review_status === "approved" ? (
              <>
                <p>این خروجی توسط بازبین مستقل تأیید شده است. این عملیات فقط draft می‌سازد و انتشار انجام نمی‌دهد؛ منبع همین نسخه و fact-check مستقل همچنان الزامی است.</p>
                <form className="ai-form-grid" onSubmit={convertOutputToDraft}>
                  <label>عنوان خبر
                    <input required minLength={8} maxLength={300} value={draftTitle} onChange={(event) => setDraftTitle(event.target.value)} />
                  </label>
                  <label>Slug انگلیسی
                    <input required dir="ltr" pattern="[a-z0-9]+(-[a-z0-9]+)*" minLength={3} maxLength={160} value={draftSlug} onChange={(event) => setDraftSlug(event.target.value)} placeholder="news-draft-slug" />
                  </label>
                  <label className="full-span">خلاصهٔ خبر
                    <textarea required minLength={20} maxLength={3000} rows={3} value={draftSummary} onChange={(event) => setDraftSummary(event.target.value)} />
                  </label>
                  <button className="newsroom-primary-button" type="submit" disabled={busy}>ذخیره به‌عنوان draft</button>
                </form>
                {createdDraftId && <p className="ai-resolved-model">شناسهٔ پیش‌نویس: <code dir="ltr">{createdDraftId}</code> · <a href="/newsroom">بازکردن میز تحریریه</a></p>}
              </>
            ) : (
              <div className="ai-review-gate">
                <strong>
                  {selectedTaskInfo.review_status === "rejected"
                    ? "این خروجی توسط بازبین رد شده است."
                    : selectedTaskInfo.review_status === "revision_requested"
                      ? "بازبین درخواست بازنگری داده است."
                      : "این خروجی هنوز تأیید مستقل انسانی ندارد."}
                </strong>
                <p>{selectedTaskInfo.review_note || "برای تبدیل به draft، خروجی باید در صندوق بازبینی مستقل توسط سردبیر ارشد، بازبین حقوق یا مدیرکل بررسی شود."}</p>
                <a href="/admin/ai/reviews">رفتن به صندوق بازبینی مستقل</a>
              </div>
            )}
          </section>

          <div className="editorial-version-list">
            {selectedTaskInfo.runs.map((run) => (
              <article key={run.id}>
                <strong>تلاش {run.attempt_number} · {run.status}</strong>
                <span>ورودی {run.input_tokens} · خروجی {run.output_tokens} توکن</span>
                <small>{run.latency_ms === null ? "زمان نامشخص" : formatNumber(run.latency_ms) + " ms"}</small>
              </article>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
