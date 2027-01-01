"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  AIAgentDefinitionDto,
  AIAgentWorkflowDefinitionDto,
  AIAgentWorkflowNodeInput,
  AIAgentWorkflowRunDto,
  AIAgentTaskDto,
  AIModelCreatePayload,
  AIModelDto,
  AIProviderCreatePayload,
  AIProviderDto,
  AIGatewayPolicyDto,
  AIUsageSummaryDto,
  OperationsWorkerHealthDto,
  ApiError,
  ApiUser,
  createAIModel,
  createAIProvider,
  getAIModels,
  getAdminAIAgents,
  getAIProviders,
  getAIGatewayPolicy,
  getAIUsageSummary,
  getAIAgentTasks,
  getOperationsWorkerHealth,
  getMyRoles,
  refreshAccessToken,
  resolveAIModel,
  rotateAIProviderKey,
  updateAIModel,
  updateAIProvider,
  updateAIGatewayPolicy,
  setAIAgentEnabled,
  createAIAgentDefinition,
  updateAIAgentDefinition,
  deactivateAIAgentDefinition,
  activateAIEmergencyStop,
  recoverAIEmergencyStop,
  getAIAgentWorkflowDefinitions,
  getAIAgentWorkflowRuns,
  createAIAgentWorkflowDefinition,
  updateAIAgentWorkflowDefinition,
  startAIAgentWorkflowRun,
  cancelAIAgentWorkflowRun,
  executeAIAgentTask,
  cancelAIAgentTask,
  retryAIAgentTask,
  requestStopAIAgentTask,
} from "@/lib/api";

const DEFAULT_TASKS = ["research", "draft", "copy_edit", "fact_check", "legal_review", "seo", "summarize", "comment_moderation"];

function splitComma(input: string): string[] {
  return [...new Set(input.split(",").map((value) => value.trim()).filter(Boolean))];
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("fa-IR").format(value);
}

export function AIControlCenter() {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [hasSuperAdminRole, setHasSuperAdminRole] = useState(false);
  const [providers, setProviders] = useState<AIProviderDto[]>([]);
  const [models, setModels] = useState<AIModelDto[]>([]);
  const [policyDraft, setPolicyDraft] = useState<AIGatewayPolicyDto | null>(null);
  const [usage, setUsage] = useState<AIUsageSummaryDto | null>(null);
  const [workerHealth, setWorkerHealth] = useState<OperationsWorkerHealthDto | null>(null);
  const [agents, setAgents] = useState<AIAgentDefinitionDto[]>([]);
  const [workflows, setWorkflows] = useState<AIAgentWorkflowDefinitionDto[]>([]);
  const [workflowRuns, setWorkflowRuns] = useState<AIAgentWorkflowRunDto[]>([]);
  const [tasks, setTasks] = useState<AIAgentTaskDto[]>([]);
  const [workflowSlug, setWorkflowSlug] = useState("");
  const [workflowName, setWorkflowName] = useState("");
  const [workflowDescription, setWorkflowDescription] = useState("");
  const [workflowNodesJson, setWorkflowNodesJson] = useState(`[
  {"node_key":"draft","agent_slug":"reporter-assistant","task_type":"draft","depends_on":[],"requires_approval":true},
  {"node_key":"copy-edit","agent_slug":"copy-editor","task_type":"copy_edit","depends_on":["draft"],"requires_approval":false}
]`);
  const [workflowEnabled, setWorkflowEnabled] = useState(false);
  const [selectedWorkflowSlug, setSelectedWorkflowSlug] = useState("");
  const [workflowRunContent, setWorkflowRunContent] = useState("");
  const [workflowRunKey, setWorkflowRunKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [resolveTask, setResolveTask] = useState("draft");
  const [resolvedModel, setResolvedModel] = useState<string | null>(null);
  const [emergencyReason, setEmergencyReason] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");

  const [providerSlug, setProviderSlug] = useState("");
  const [providerName, setProviderName] = useState("");
  const [providerType, setProviderType] = useState<AIProviderCreatePayload["provider_type"]>("openai_compatible");
  const [providerUrl, setProviderUrl] = useState("https://api.groq.com/openai/v1");
  const [providerKey, setProviderKey] = useState("");
  const [providerEnabled, setProviderEnabled] = useState(false);

  const [modelProviderId, setModelProviderId] = useState("");
  const [modelKey, setModelKey] = useState("");
  const [modelName, setModelName] = useState("");
  const [modelContext, setModelContext] = useState("8192");
  const [modelCapabilities, setModelCapabilities] = useState("text");
  const [modelTasks, setModelTasks] = useState("draft, summarize");
  const [modelBilling, setModelBilling] = useState<AIModelDto["billing_tier"]>("unknown");
  const [modelLicense, setModelLicense] = useState("");
  const [modelCommercial, setModelCommercial] = useState("unknown");
  const [modelInputCost, setModelInputCost] = useState("");
  const [modelOutputCost, setModelOutputCost] = useState("");

  const [routeJson, setRouteJson] = useState("{}");
  const [agentEditingSlug, setAgentEditingSlug] = useState<string | null>(null);
  const [agentSlug, setAgentSlug] = useState("");
  const [agentName, setAgentName] = useState("");
  const [agentDescription, setAgentDescription] = useState("");
  const [agentPrompt, setAgentPrompt] = useState("");
  const [agentTasks, setAgentTasks] = useState("draft");
  const [agentRoles, setAgentRoles] = useState("reporter, section_editor");
  const [agentModelId, setAgentModelId] = useState("");
  const [agentDailyRequestLimit, setAgentDailyRequestLimit] = useState("");
  const [agentDailyTokenLimit, setAgentDailyTokenLimit] = useState("");
  const [agentMonthlyBudget, setAgentMonthlyBudget] = useState("");


  async function loadAll() {
    const [providerRows, modelRows, currentPolicy, usageSummary, agentRows, workerStatus, workflowRows, workflowRunRows, taskRows] = await Promise.all([
      getAIProviders(),
      getAIModels(),
      getAIGatewayPolicy(),
      getAIUsageSummary(),
      getAdminAIAgents(),
      getOperationsWorkerHealth(),
      getAIAgentWorkflowDefinitions(),
      getAIAgentWorkflowRuns(),
      getAIAgentTasks(),
    ]);
    setProviders(providerRows);
    setModels(modelRows);
    setPolicyDraft(currentPolicy);
    setRouteJson(JSON.stringify(currentPolicy.task_routes ?? {}, null, 2));
    setUsage(usageSummary);
    setAgents(agentRows);
    setWorkerHealth(workerStatus);
    setWorkflows(workflowRows);
    setWorkflowRuns(workflowRunRows);
    setTasks(taskRows);
    if (!selectedWorkflowSlug && workflowRows[0]) setSelectedWorkflowSlug(workflowRows[0].slug);
    if (!modelProviderId && providerRows[0]) setModelProviderId(providerRows[0].id);
  }

  useEffect(() => {
    let active = true;
    refreshAccessToken()
      .then(async (currentUser) => {
        if (!active) return;
        setUser(currentUser);
        const roles = await getMyRoles();
        if (!active) return;
        const isSuperAdmin = roles.includes("super_admin");
        setHasSuperAdminRole(isSuperAdmin);
        if (isSuperAdmin) await loadAll();
      })
      .catch((error: unknown) => {
        if (active) setMessage(error instanceof ApiError ? error.message : "ابتدا وارد حساب مدیر شوید.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function runAction(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setMessage("");
    setResolvedModel(null);
    try {
      await action();
      setMessage(success);
      await loadAll();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "عملیات کامل نشد.");
    } finally {
      setBusy(false);
    }
  }

  function resetAgentForm() {
    setAgentEditingSlug(null);
    setAgentSlug("");
    setAgentName("");
    setAgentDescription("");
    setAgentPrompt("");
    setAgentTasks("draft");
    setAgentRoles("reporter, section_editor");
    setAgentModelId("");
    setAgentDailyRequestLimit("");
    setAgentDailyTokenLimit("");
    setAgentMonthlyBudget("");
  }

  function editAgentDefinition(agent: AIAgentDefinitionDto) {
    setAgentEditingSlug(agent.slug);
    setAgentSlug(agent.slug);
    setAgentName(agent.display_name);
    setAgentDescription(agent.description);
    // The existing prompt is encrypted and intentionally never returned to the browser.
    // Leaving this field empty keeps the current prompt unchanged.
    setAgentPrompt("");
    setAgentTasks(agent.supported_tasks.join(", "));
    setAgentRoles(agent.allowed_roles.join(", "));
    setAgentModelId(agent.assigned_model_id ?? "");
    setAgentDailyRequestLimit(agent.daily_request_limit == null ? "" : String(agent.daily_request_limit));
    setAgentDailyTokenLimit(agent.daily_token_limit == null ? "" : String(agent.daily_token_limit));
    setAgentMonthlyBudget(agent.monthly_budget_usd == null ? "" : String(agent.monthly_budget_usd));
    setMessage("عامل انتخاب شد. برای حفظ prompt فعلی، فیلد دستور را خالی بگذارید؛ واردکردن prompt جدید نسخه را افزایش می‌دهد.");
  }

  async function submitAgentDefinition(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const tasks = splitComma(agentTasks);
    const roles = splitComma(agentRoles);
    if (!tasks.length || !roles.length) {
      setMessage("حداقل یک وظیفه و یک نقش مجاز باید ثبت شود.");
      return;
    }
    const allowedTasks = new Set(["draft", "copy_edit", "summarize", "headline_suggestions", "claim_extraction", "seo", "comment_moderation"]);
    const allowedRoles = new Set(["reporter", "section_editor", "editor_in_chief", "super_admin", "fact_checker", "legal_reviewer"]);
    if (tasks.some((value) => !allowedTasks.has(value)) || roles.some((value) => !allowedRoles.has(value))) {
      setMessage("وظیفه یا نقش انتخاب‌شده در فهرست مجاز Agentها نیست.");
      return;
    }
    if (!agentEditingSlug && agentPrompt.trim().length < 30) {
      setMessage("برای ایجاد Agent جدید، prompt حداقل ۳۰ نویسه‌ای لازم است.");
      return;
    }
    if (agentPrompt.trim() && agentPrompt.trim().length < 30) {
      setMessage("prompt جدید باید حداقل ۳۰ نویسه داشته باشد.");
      return;
    }
    const dailyRequestLimit = agentDailyRequestLimit.trim() ? Number(agentDailyRequestLimit) : null;
    const dailyTokenLimit = agentDailyTokenLimit.trim() ? Number(agentDailyTokenLimit) : null;
    const monthlyBudget = agentMonthlyBudget.trim() ? Number(agentMonthlyBudget) : null;
    if (
      (dailyRequestLimit !== null && (!Number.isSafeInteger(dailyRequestLimit) || dailyRequestLimit < 1)) ||
      (dailyTokenLimit !== null && (!Number.isSafeInteger(dailyTokenLimit) || dailyTokenLimit < 1)) ||
      (monthlyBudget !== null && (!Number.isFinite(monthlyBudget) || monthlyBudget < 0))
    ) {
      setMessage("سقف درخواست و توکن باید عدد صحیح مثبت و بودجه ماهانه عدد صفر یا بیشتر باشد.");
      return;
    }
    const payload = {
      display_name: agentName.trim(),
      description: agentDescription.trim(),
      supported_tasks: tasks as Array<"draft" | "copy_edit" | "summarize" | "headline_suggestions" | "claim_extraction" | "seo">,
      allowed_roles: roles as Array<"reporter" | "section_editor" | "editor_in_chief" | "super_admin" | "fact_checker" | "legal_reviewer">,
      assigned_model_id: agentModelId || null,
      daily_request_limit: dailyRequestLimit,
      daily_token_limit: dailyTokenLimit,
      monthly_budget_usd: monthlyBudget,
    };
    await runAction(async () => {
      if (agentEditingSlug) {
        await updateAIAgentDefinition(agentEditingSlug, {
          ...payload,
          ...(agentPrompt.trim() ? { system_prompt: agentPrompt.trim() } : {}),
        });
      } else {
        await createAIAgentDefinition({
          slug: agentSlug.trim().toLowerCase(),
          ...payload,
          system_prompt: agentPrompt.trim(),
          enabled: false,
          allowed_tools: [],
        });
      }
      resetAgentForm();
    }, agentEditingSlug
      ? "تعریف عامل به‌روزرسانی شد؛ در صورت تغییر prompt نسخه افزایش یافت."
      : "Agent سفارشی با وضعیت غیرفعال ساخته شد.");
  }

  async function deactivateAgent(slug: string) {
    await runAction(
      () => deactivateAIAgentDefinition(slug),
      "Agent به‌صورت نرم غیرفعال شد؛ سابقه و taskهای پیشین حفظ شدند.",
    );
  }

  async function submitProvider(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload: AIProviderCreatePayload = {
      slug: providerSlug,
      display_name: providerName,
      provider_type: providerType,
      base_url: providerUrl || undefined,
      api_key: providerKey || undefined,
      enabled: providerEnabled,
    };
    await runAction(async () => {
      await createAIProvider(payload);
      setProviderSlug("");
      setProviderName("");
      setProviderKey("");
      setProviderEnabled(false);
    }, "ارائه‌دهنده ثبت شد؛ کلید فقط به‌صورت رمز‌شده ذخیره شده است.");
  }

  async function submitModel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!modelProviderId) {
      setMessage("ابتدا یک ارائه‌دهنده ثبت کنید.");
      return;
    }
    const commercial = modelCommercial === "unknown" ? null : modelCommercial === "true";
    const payload: AIModelCreatePayload = {
      provider_id: modelProviderId,
      model_key: modelKey,
      display_name: modelName,
      max_context_tokens: Number(modelContext),
      capabilities: splitComma(modelCapabilities),
      supported_tasks: splitComma(modelTasks),
      billing_tier: modelBilling,
      license_name: modelLicense || null,
      commercial_use_allowed: commercial,
      input_cost_per_million: modelInputCost ? Number(modelInputCost) : null,
      output_cost_per_million: modelOutputCost ? Number(modelOutputCost) : null,
      enabled: false,
    };
    await runAction(async () => {
      await createAIModel(payload);
      setModelKey("");
      setModelName("");
      setModelLicense("");
      setModelInputCost("");
      setModelOutputCost("");
    }, "مدل ثبت شد و تا فعال‌سازی مدیر غیرفعال باقی می‌ماند.");
  }

  async function triggerEmergencyStop() {
    if (emergencyReason.trim().length < 15) return;
    await runAction(
      async () => {
        await activateAIEmergencyStop(emergencyReason.trim());
        setEmergencyReason("");
      },
      "توقف اضطراری ثبت شد؛ کارهای صف‌شده لغو و کارهای جاری برای توقف علامت‌گذاری شدند.",
    );
  }

  async function recoverEmergencyStop() {
    if (recoveryReason.trim().length < 20) return;
    await runAction(
      async () => {
        await recoverAIEmergencyStop(recoveryReason.trim());
        setRecoveryReason("");
      },
      "قفل اضطراری برداشته شد؛ AI همچنان خاموش و سطح خودمختاری صفر باقی ماند.",
    );
  }

  async function savePolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!policyDraft) return;
    let taskRoutes: Record<string, string>;
    try {
      const parsed: unknown = JSON.parse(routeJson);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Routes must be a JSON object.");
      }
      taskRoutes = parsed as Record<string, string>;
    } catch {
      setMessage("JSON مسیرهای وظیفه معتبر نیست.");
      return;
    }
    await runAction(async () => {
      await updateAIGatewayPolicy({
        ai_enabled: policyDraft.ai_enabled,
        autonomy_level: policyDraft.autonomy_level,
        allow_paid_models: policyDraft.allow_paid_models,
        daily_request_limit: policyDraft.daily_request_limit,
        daily_token_limit: policyDraft.daily_token_limit,
        monthly_budget_usd: policyDraft.monthly_budget_usd,
        max_output_tokens: policyDraft.max_output_tokens,
        default_model_id: policyDraft.default_model_id,
        fallback_model_id: policyDraft.fallback_model_id,
        task_routes: taskRoutes,
      });
    }, "سیاست AI Gateway ذخیره شد.");
  }

  async function submitWorkflowDefinition(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let nodes: AIAgentWorkflowNodeInput[];
    try {
      const parsed: unknown = JSON.parse(workflowNodesJson);
      if (!Array.isArray(parsed) || parsed.length < 1 || parsed.length > 12) {
        throw new Error("Workflow must contain 1–12 nodes.");
      }
      nodes = parsed as AIAgentWorkflowNodeInput[];
    } catch {
      setMessage("تعریف گره‌های workflow باید JSON معتبر با ۱ تا ۱۲ گره باشد.");
      return;
    }
    await runAction(async () => {
      await createAIAgentWorkflowDefinition({
        slug: workflowSlug.trim().toLowerCase(),
        display_name: workflowName.trim(),
        description: workflowDescription.trim(),
        nodes,
        enabled: workflowEnabled,
      });
      setWorkflowSlug("");
      setWorkflowName("");
      setWorkflowDescription("");
    }, "Workflow ثبت شد؛ گراف در Backend از نظر وابستگی و چرخه اعتبارسنجی می‌شود.");
  }

  async function toggleWorkflow(workflow: AIAgentWorkflowDefinitionDto) {
    await runAction(
      () => updateAIAgentWorkflowDefinition(workflow.slug, { enabled: !workflow.enabled }),
      workflow.enabled ? "Workflow غیرفعال شد." : "Workflow فعال شد.",
    );
  }

  async function startWorkflowRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedWorkflowSlug || workflowRunContent.trim().length < 1) return;
    const idempotencyKey = workflowRunKey.trim() || crypto.randomUUID();
    setWorkflowRunKey(idempotencyKey);
    setBusy(true);
    setMessage("");
    try {
      await startAIAgentWorkflowRun(selectedWorkflowSlug, workflowRunContent.trim(), idempotencyKey);
      setMessage("اجرای Workflow ثبت شد؛ وضعیت هر گره و نقطهٔ approval در فهرست اجراها قابل پیگیری است.");
      setWorkflowRunContent("");
      setWorkflowRunKey("");
      await loadAll();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "اجرای Workflow شروع نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function cancelWorkflowRun(runId: string) {
    await runAction(
      () => cancelAIAgentWorkflowRun(runId),
      "Workflow متوقف شد؛ taskهای صف‌شده لغو و taskهای در حال اجرا برای توقف علامت‌گذاری شدند.",
    );
  }

  async function testModelResolution() {
    setBusy(true);
    setMessage("");
    setResolvedModel(null);
    try {
      const response = await resolveAIModel(resolveTask);
      setResolvedModel(response.provider_slug + " / " + response.model_key + " · " + response.billing_tier);
      setMessage("مسیر مدل برای این task در سیاست فعلی مجاز است. این آزمون، اجرای inference را فراخوانی نمی‌کند.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "انتخاب مدل انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری AI Control Center...</p></main>;
  if (!user || !hasSuperAdminRole) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/">← بازگشت</a>
        <section className="newsroom-empty">
          <h1>دسترسی مدیرکل لازم است</h1>
          <p>مدیریت providerها، کلیدها و سیاست مدل‌ها فقط برای super_admin مجاز است.</p>
          <a className="newsroom-primary-link" href="/login">ورود</a>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">AI Model Control Center</span>
        <h1>دروازهٔ مرکزی مدل‌های هوش مصنوعی</h1>
        <p>مدیریت امن ارائه‌دهندگان، مدل‌ها، محدودیت مصرف و سیاست سطح خودمختاری تحریریه.</p>
        <div className="ai-safety-banner">
          <strong>وضعیت فعلی: رجیستری و سیاست مدیریتی</strong>
          <span>Adapterهای OpenAI-compatible، Anthropic، Gemini و Ollama پیاده‌سازی شده‌اند؛ پس از ثبت provider/model مجاز، کلید و سیاست، worker می‌تواند taskها را اجرا کند. هیچ provider یا مدلی از پیش فعال نیست و هیچ مدل پولی به‌عنوان رایگان فرض نمی‌شود.</span>
        </div>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}
      {resolvedModel && <p className="ai-resolved-model">{resolvedModel}</p>}

      {workerHealth && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Background services</span><h2>وضعیت workerها</h2></div>
            <span className={workerHealth.redis_available ? "session-active" : "session-revoked"}>
              {workerHealth.redis_available ? "Redis متصل" : "Redis در دسترس نیست"}
            </span>
          </div>
          <div className="ai-worker-status-grid">
            {workerHealth.workers.map((worker) => (
              <article key={worker.worker}>
                <span className="eyebrow">{worker.worker}</span>
                <strong className={"ai-worker-state state-" + worker.status}>
                  {({
                    starting: "در حال شروع",
                    idle: "آماده و بیکار",
                    busy: "در حال پردازش",
                    error: "خطا",
                    stale: "heartbeat منقضی",
                    unknown: "هنوز heartbeat دریافت نشده",
                    unavailable: "غیرقابل دسترس",
                  } as Record<string, string>)[worker.status] ?? worker.status}
                </strong>
                <small>
                  {worker.last_seen_at
                    ? "آخرین heartbeat: " + new Date(worker.last_seen_at).toLocaleString("fa-IR")
                    : "آخرین heartbeat ثبت نشده"}
                </small>
                <small>
                  {worker.age_seconds === null
                    ? "سن heartbeat نامشخص"
                    : formatNumber(worker.age_seconds) + " ثانیه قبل"}
                </small>
              </article>
            ))}
          </div>
          <p className="tip-privacy-note">
            وضعیت هر worker از heartbeat با TTL در Redis خوانده می‌شود؛
            وضعیت stale به معنای توقف یا از دست رفتن ارتباط worker است.
            زمان بررسی: {new Date(workerHealth.checked_at).toLocaleString("fa-IR")}
          </p>
        </section>
      )}

      {usage && (
        <section className="ai-usage-grid">
          <article><span>درخواست امروز</span><strong>{formatNumber(usage.requests_today)}</strong><small>موفق {formatNumber(usage.successful_today)} · ناموفق {formatNumber(usage.failed_today)}</small></article>
          <article><span>توکن ورودی امروز</span><strong>{formatNumber(usage.input_tokens_today)}</strong><small>از ledger ثبت‌شده</small></article>
          <article><span>توکن خروجی امروز</span><strong>{formatNumber(usage.output_tokens_today)}</strong><small>از ledger ثبت‌شده</small></article>
          <article><span>هزینهٔ تخمینی امروز</span><strong>{"$" + usage.estimated_cost_today_usd.toFixed(4)}</strong><small>{"ماه جاری: $" + usage.estimated_cost_this_month_usd.toFixed(4)}</small></article>
        </section>
      )}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Providers</span><h2>ارائه‌دهندگان</h2></div><span className="newsroom-count">{providers.length} مورد</span></div>
        {providers.length === 0 ? <p className="news-empty">ارائه‌دهنده‌ای ثبت نشده است.</p> : (
          <div className="ai-provider-list">
            {providers.map((provider) => (
              <article className="ai-provider-item" key={provider.id}>
                <div>
                  <span className={provider.enabled ? "session-active" : "session-revoked"}>{provider.enabled ? "فعال" : "غیرفعال"}</span>
                  <h3>{provider.display_name}</h3>
                  <p>{provider.slug} · {provider.provider_type}</p>
                  <code dir="ltr">{provider.base_url}</code>
                  <small>{provider.has_credential ? "کلید رمز‌شده ثبت شده است" : "بدون کلید"}</small>
                </div>
                <div className="ai-provider-actions">
                  <button disabled={busy} onClick={() => runAction(() => updateAIProvider(provider.id, { enabled: !provider.enabled }), "وضعیت provider تغییر کرد.")}>{provider.enabled ? "غیرفعال‌سازی" : "فعال‌سازی"}</button>
                  <button disabled={busy} onClick={() => {
                    const value = window.prompt("کلید جدید provider را وارد کنید؛ مقدار فقط برای جایگزینی ارسال می‌شود.");
                    if (value) void runAction(() => rotateAIProviderKey(provider.id, value), "کلید provider رمزنگاری و جایگزین شد.");
                  }}>چرخش کلید</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Provider registration</span><h2>ثبت ارائه‌دهندهٔ جدید</h2></div></div>
        <form className="ai-form-grid" onSubmit={submitProvider}>
          <label>شناسهٔ provider<input required minLength={2} maxLength={80} pattern="[a-z0-9]+(-[a-z0-9]+)*" dir="ltr" value={providerSlug} onChange={(event) => setProviderSlug(event.target.value)} placeholder="my-groq" /></label>
          <label>نام نمایشی<input required minLength={2} maxLength={160} value={providerName} onChange={(event) => setProviderName(event.target.value)} /></label>
          <label>نوع اتصال<select value={providerType} onChange={(event) => {
            const next = event.target.value as AIProviderCreatePayload["provider_type"];
            setProviderType(next);
            if (next === "anthropic") setProviderUrl("https://api.anthropic.com/v1");
            else if (next === "gemini") setProviderUrl("https://generativelanguage.googleapis.com/v1beta");
            else if (next === "ollama") setProviderUrl("http://host.docker.internal:11434");
            else setProviderUrl("https://api.groq.com/openai/v1");
          }}><option value="openai_compatible">OpenAI-compatible</option><option value="anthropic">Anthropic</option><option value="gemini">Google Gemini</option><option value="ollama">Ollama محلی</option></select></label>
          <label>Base URL<input required minLength={8} maxLength={500} dir="ltr" value={providerUrl} onChange={(event) => setProviderUrl(event.target.value)} /></label>
          <label>API Key<input type="password" autoComplete="new-password" minLength={8} maxLength={4096} required={providerType !== "ollama"} dir="ltr" value={providerKey} onChange={(event) => setProviderKey(event.target.value)} placeholder={providerType === "ollama" ? "برای Ollama محلی معمولاً لازم نیست" : "کلید فقط رمز‌شده ذخیره می‌شود"} /></label>
          <label className="ai-inline-check"><input type="checkbox" checked={providerEnabled} onChange={(event) => setProviderEnabled(event.target.checked)} /> فعال‌سازی بلافاصله پس از ثبت</label>
          <button className="newsroom-primary-button" type="submit" disabled={busy}>ثبت امن provider</button>
        </form>
        <p className="tip-privacy-note">فقط hostnameهای از پیش مجاز پذیرفته می‌شوند. endpointهای ابری باید HTTPS باشند؛ Ollama فقط به آدرس‌های محلی مشخص محدود است.</p>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Model catalog</span><h2>کاتالوگ مدل‌ها</h2></div><span className="newsroom-count">{models.length} مدل</span></div>
        {models.length === 0 ? <p className="news-empty">مدلی ثبت نشده است.</p> : (
          <div className="ai-model-list">
            {models.map((model) => (
              <article className="ai-model-item" key={model.id}>
                <div>
                  <span className={"newsroom-risk " + (model.billing_tier === "free" ? "risk-routine" : model.billing_tier === "paid" ? "risk-high" : "risk-sensitive")}>{model.billing_tier}</span>
                  <h3>{model.display_name}</h3>
                  <code dir="ltr">{model.provider_slug} / {model.model_key}</code>
                  <p>{formatNumber(model.max_context_tokens)} context · {model.capabilities.join(", ") || "بدون capability"} · {model.supported_tasks.join(", ") || "بدون task"}</p>
                  <small>مجوز: {model.license_name || "نامشخص"} · استفاده تجاری: {model.commercial_use_allowed === null ? "نامشخص" : model.commercial_use_allowed ? "مجاز" : "غیرمجاز"}</small>
                </div>
                <button disabled={busy} onClick={() => runAction(() => updateAIModel(model.id, { enabled: !model.enabled }), "وضعیت مدل تغییر کرد.")}>{model.enabled ? "خاموش‌کردن مدل" : "فعال‌سازی مدل"}</button>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Model registration</span><h2>ثبت مدل</h2></div></div>
        <form className="ai-form-grid" onSubmit={submitModel}>
          <label>ارائه‌دهنده<select required value={modelProviderId} onChange={(event) => setModelProviderId(event.target.value)}><option value="">انتخاب کنید</option>{providers.map((provider) => <option key={provider.id} value={provider.id}>{provider.display_name} ({provider.slug})</option>)}</select></label>
          <label>شناسه مدل در API<input required minLength={1} maxLength={200} dir="ltr" value={modelKey} onChange={(event) => setModelKey(event.target.value)} /></label>
          <label>نام نمایشی<input required minLength={2} maxLength={200} value={modelName} onChange={(event) => setModelName(event.target.value)} /></label>
          <label>Context tokens<input type="number" min={1} max={2000000} required value={modelContext} onChange={(event) => setModelContext(event.target.value)} /></label>
          <label>Capabilities<input value={modelCapabilities} onChange={(event) => setModelCapabilities(event.target.value)} placeholder="text, vision, reasoning" /></label>
          <label>وظایف مجاز<input value={modelTasks} onChange={(event) => setModelTasks(event.target.value)} placeholder={DEFAULT_TASKS.join(", ")} /></label>
          <label>وضعیت هزینه<select value={modelBilling} onChange={(event) => setModelBilling(event.target.value as AIModelDto["billing_tier"])}><option value="unknown">نامشخص — مسدود در free-only</option><option value="free">رایگان — فقط پس از راستی‌آزمایی قرارداد</option><option value="paid">پولی</option></select></label>
          <label>نام مجوز<input maxLength={200} value={modelLicense} onChange={(event) => setModelLicense(event.target.value)} /></label>
          <label>استفاده تجاری<select value={modelCommercial} onChange={(event) => setModelCommercial(event.target.value)}><option value="unknown">نامشخص</option><option value="true">مجاز</option><option value="false">غیرمجاز</option></select></label>
          <label>هزینه ورودی / ۱M tokens<input type="number" min={0} step="0.000001" value={modelInputCost} onChange={(event) => setModelInputCost(event.target.value)} /></label>
          <label>هزینه خروجی / ۱M tokens<input type="number" min={0} step="0.000001" value={modelOutputCost} onChange={(event) => setModelOutputCost(event.target.value)} /></label>
          <button className="newsroom-primary-button" type="submit" disabled={busy || providers.length === 0}>ثبت مدل غیرفعال</button>
        </form>
      </section>


      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Agent Governance</span><h2>مدیریت عامل‌های تحریریه</h2></div>
          <span className="newsroom-count">{agents.length} عامل</span>
        </div>
        <p className="tip-privacy-note">عامل‌ها دستور نسخه‌بندی‌شده و مجوز task محدود دارند. حتی عامل فعال‌شده اجازهٔ انتشار، تغییر وضعیت خبر یا دسترسی به ابزار خارجی ندارد.</p>
        <form className="ai-agent-definition-form ai-form-grid" onSubmit={submitAgentDefinition}>
          <div className="ai-agent-form-title">
            <h3>{agentEditingSlug ? "ویرایش عامل موجود" : "ایجاد عامل سفارشی"}</h3>
            {agentEditingSlug && <button type="button" className="session-revoke-button" onClick={resetAgentForm}>لغو ویرایش</button>}
          </div>
          <label>شناسهٔ یکتا (slug)
            <input value={agentSlug} onChange={(event) => setAgentSlug(event.target.value)} dir="ltr"
              pattern="[a-z0-9]+(?:-[a-z0-9]+)*" maxLength={80} required disabled={Boolean(agentEditingSlug)}
              placeholder="مثلاً newsroom-research-assistant" />
          </label>
          <label>نام نمایشی
            <input value={agentName} onChange={(event) => setAgentName(event.target.value)} minLength={2} maxLength={160} required />
          </label>
          <label className="full-span">توضیح
            <textarea value={agentDescription} onChange={(event) => setAgentDescription(event.target.value)} rows={2}
              minLength={10} maxLength={500} required />
          </label>
          <label className="full-span">System prompt جدید
            <textarea value={agentPrompt} onChange={(event) => setAgentPrompt(event.target.value)} rows={5}
              minLength={30} maxLength={16000}
              placeholder={agentEditingSlug ? "خالی بگذارید تا prompt فعلی حفظ شود؛ برای جایگزینی، prompt کامل جدید را وارد کنید." : "قواعد رفتاری، محدودیت‌ها، عدم جعل منبع و الزام بازبینی انسانی را دقیق بنویسید."}
              required={!agentEditingSlug} />
          </label>
          <label>وظایف مجاز (با کاما جدا کنید)
            <input value={agentTasks} onChange={(event) => setAgentTasks(event.target.value)} dir="ltr"
              placeholder="draft, summarize, copy_edit" required />
          </label>
          <label>مدل اختصاصی عامل
            <select value={agentModelId} onChange={(event) => setAgentModelId(event.target.value)}>
              <option value="">استفاده از مسیریابی سراسری وظیفه</option>
              {models.map((model) => (
                <option key={model.id} value={model.id} disabled={!model.enabled}>
                  {model.display_name} · {model.billing_tier}{model.enabled ? "" : " · غیرفعال"}
                </option>
              ))}
            </select>
          </label>
          <label>سقف درخواست روزانه
            <input type="number" min="1" max="1000000" step="1" value={agentDailyRequestLimit}
              onChange={(event) => setAgentDailyRequestLimit(event.target.value)} placeholder="ارث‌بری از سقف سراسری" />
          </label>
          <label>سقف توکن روزانه
            <input type="number" min="1" max="1000000000" step="1" value={agentDailyTokenLimit}
              onChange={(event) => setAgentDailyTokenLimit(event.target.value)} placeholder="ارث‌بری از سقف سراسری" />
          </label>
          <label>بودجه ماهانه اختصاصی (USD)
            <input type="number" min="0" max="1000000" step="0.01" value={agentMonthlyBudget}
              onChange={(event) => setAgentMonthlyBudget(event.target.value)} placeholder="ارث‌بری از بودجه سراسری" />
          </label>
          <p className="tip-privacy-note full-span">مقدار خالی برای سقف‌های مصرف به معنی استفاده از سیاست سراسری است؛ مقدار صفر برای بودجه ماهانه، مصرف پولی را عملاً مسدود می‌کند.</p>
          <p className="tip-privacy-note full-span">
            Prompt ذخیره‌شده قابل بازیابی نیست و فقط رمز‌شده نگهداری می‌شود. ابزارها، اینترنت، shell و دسترسی مستقیم به DB فعلاً قفل هستند؛ عامل جدید نیز تا فعال‌سازی مستقل مدیر غیرفعال می‌ماند.
          </p>
          <div className="ai-agent-form-actions full-span">
            <button type="submit" className="newsroom-primary-button" disabled={busy || !agentName.trim() || !agentDescription.trim() || (!agentEditingSlug && !agentSlug.trim())}>
              {busy ? "در حال ذخیره..." : agentEditingSlug ? "ذخیره تغییرات عامل" : "ایجاد عامل غیرفعال"}
            </button>
          </div>
        </form>

        <div className="ai-agent-admin-list">
          {agents.map((agent) => (
            <article key={agent.id} className="ai-agent-admin-item">
              <div>
                <span className={agent.enabled ? "session-active" : "session-revoked"}>{agent.enabled ? "فعال" : "غیرفعال"}</span>
                <h3>{agent.display_name}</h3>
                <p>{agent.description}</p>
                <small>{agent.slug} · نسخه دستور {agent.prompt_version} · وظایف: {agent.supported_tasks.join("، ")}</small>
                <small>نقش‌ها: {agent.allowed_roles.join("، ")} · ابزارهای مجاز: {agent.allowed_tools.length}</small>
                <small>مدل: {models.find((model) => model.id === agent.assigned_model_id)?.display_name ?? "مسیریابی سراسری"}</small>
                <small>سقف‌ها: {agent.daily_request_limit ?? "سراسری"} درخواست/روز · {agent.daily_token_limit ?? "سراسری"} توکن/روز · {agent.monthly_budget_usd == null ? "سراسری" : agent.monthly_budget_usd + " USD"}/ماه</small>
              </div>
              <div className="ai-agent-row-actions">
                <button type="button" disabled={busy} onClick={() => editAgentDefinition(agent)}>ویرایش</button>
                <button type="button" disabled={busy} onClick={() => runAction(
                  () => setAIAgentEnabled(agent.slug, !agent.enabled),
                  "وضعیت عامل به‌روزرسانی شد.",
                )}>{agent.enabled ? "غیرفعال‌سازی" : "فعال‌سازی"}</button>
                <button type="button" className="session-revoke-button" disabled={busy || !agent.enabled} onClick={() => void deactivateAgent(agent.slug)}>توقف نرم</button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="newsroom-panel" aria-labelledby="ai-workflow-orchestration-title">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">DAG Orchestrator · Multi-agent workflows</span><h2 id="ai-workflow-orchestration-title">گردش کار چندعاملی</h2></div>
          <span className="newsroom-count">{workflows.length} workflow · {workflowRuns.length} اجرا</span>
        </div>
        <p className="tip-privacy-note">
          هر گره فقط خروجی dependencyهای اعلام‌شده را دریافت می‌کند. گره‌های نیازمند تأیید تا تصمیم مستقل در «صف بازبینی AI» متوقف می‌مانند. چرخه‌ها، Agent غیرفعال و ابزارهای خارج از sandbox در Backend رد می‌شوند؛ هیچ خروجی این مسیر منتشر نمی‌شود.
        </p>
        <div className="ai-agent-admin-list">
          {workflows.map((workflow) => (
            <article key={workflow.id} className="ai-agent-admin-item">
              <div>
                <span className={workflow.enabled ? "session-active" : "session-revoked"}>{workflow.enabled ? "فعال" : "غیرفعال"}</span>
                <h3>{workflow.display_name}</h3>
                <p>{workflow.description}</p>
                <small dir="ltr">{workflow.slug} · {workflow.nodes.length} nodes</small>
                <small>{workflow.nodes.map((node) => node.node_key + " ← " + (node.depends_on.join(", ") || "root")).join(" · ")}</small>
              </div>
              <div className="ai-agent-row-actions">
                <button type="button" disabled={busy} onClick={() => setSelectedWorkflowSlug(workflow.slug)}>انتخاب اجرا</button>
                <button type="button" disabled={busy} onClick={() => void toggleWorkflow(workflow)}>{workflow.enabled ? "غیرفعال‌سازی" : "فعال‌سازی"}</button>
              </div>
            </article>
          ))}
        </div>
        <form className="ai-form-grid" onSubmit={submitWorkflowDefinition}>
          <div className="full-span"><h3>تعریف Workflow جدید</h3></div>
          <label>Slug <input dir="ltr" value={workflowSlug} onChange={(event) => setWorkflowSlug(event.target.value)} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" minLength={2} maxLength={80} required /></label>
          <label>نام نمایشی <input value={workflowName} onChange={(event) => setWorkflowName(event.target.value)} minLength={2} maxLength={180} required /></label>
          <label className="full-span">توضیح <textarea rows={2} value={workflowDescription} onChange={(event) => setWorkflowDescription(event.target.value)} minLength={10} maxLength={1000} required /></label>
          <label className="full-span">گره‌ها و وابستگی‌ها (JSON)
            <textarea dir="ltr" rows={8} value={workflowNodesJson} onChange={(event) => setWorkflowNodesJson(event.target.value)} />
          </label>
          <label className="ai-inline-check"><input type="checkbox" checked={workflowEnabled} onChange={(event) => setWorkflowEnabled(event.target.checked)} /> فعال‌سازی پس از ساخت</label>
          <button type="submit" className="newsroom-primary-button" disabled={busy || !workflowSlug.trim() || !workflowName.trim() || !workflowDescription.trim()}>ثبت گراف Workflow</button>
        </form>
        <div className="ai-agent-workflow-run">
          <h3>اجرای Workflow</h3>
          <form className="ai-form-grid" onSubmit={startWorkflowRun}>
            <label>Workflow فعال
              <select value={selectedWorkflowSlug} onChange={(event) => setSelectedWorkflowSlug(event.target.value)}>
                <option value="">انتخاب کنید</option>
                {workflows.filter((workflow) => workflow.enabled).map((workflow) => <option value={workflow.slug} key={workflow.id}>{workflow.display_name}</option>)}
              </select>
            </label>
            <label className="full-span">محتوای ورودی
              <textarea rows={5} maxLength={30000} value={workflowRunContent} onChange={(event) => setWorkflowRunContent(event.target.value)} placeholder="متن یا شواهد اولیه‌ای که مجاز به پردازش آن هستید..." />
            </label>
            <button type="submit" className="newsroom-primary-button" disabled={busy || !selectedWorkflowSlug || !workflowRunContent.trim()}>شروع اجرای idempotent</button>
          </form>
          <div className="ai-agent-admin-list">
            {workflowRuns.map((run) => (
              <article key={run.id} className="ai-agent-admin-item">
                <div>
                  <span className={run.status === "completed" ? "session-active" : run.status === "failed" || run.status === "cancelled" ? "session-revoked" : "newsroom-count"}>{run.status}</span>
                  <h3>{run.workflow_name}</h3>
                  <small dir="ltr">{run.id} · {run.input_digest.slice(0, 12)}</small>
                  <p>{run.nodes.map((node) => node.node_key + ": " + node.status + (node.review_decision ? " (" + node.review_decision + ")" : "")).join(" · ")}</p>
                  {run.error_code && <small>{run.error_code}</small>}
                </div>
                <div className="ai-agent-row-actions">
                  {["queued", "running", "awaiting_approval", "needs_revision"].includes(run.status) && (
                    <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void cancelWorkflowRun(run.id)}>توقف اجرا</button>
                  )}
                </div>
              </article>
            ))}
            {workflowRuns.length === 0 && <p className="news-empty">هنوز Workflow اجرا نشده است.</p>}
          </div>
        </div>
      </section>

      <section className="newsroom-panel" aria-labelledby="ai-task-operations-title">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Task operations · Audit-aware controls</span><h2 id="ai-task-operations-title">مدیریت وظایف عامل‌ها</h2></div>
          <span className="newsroom-count">{tasks.length} وظیفه</span>
        </div>
        <p className="tip-privacy-note">
          مدیر می‌تواند Task صف‌شده را اجرا یا لغو کند، برای Task در حال اجرا درخواست توقف همکارانه ثبت کند و Task ناموفق مستقل را با حفظ تاریخچه دوباره در صف بگذارد. Taskهای متصل به DAG فقط از مسیر مدیریت Workflow قابل کنترل مجدد هستند.
        </p>
        <div className="ai-agent-admin-list">
          {tasks.map((task) => (
            <article key={task.id} className="ai-agent-admin-item">
              <div>
                <span className={task.status === "completed" ? "session-active" : task.status === "failed" || task.status === "cancelled" ? "session-revoked" : "newsroom-count"}>
                  {task.status}{task.stop_requested_at ? " · توقف درخواست شده" : ""}
                </span>
                <h3>{task.agent_slug} · {task.task_type}</h3>
                <small dir="ltr">{task.id} · تلاش مدل: {formatNumber(task.attempts)}</small>
                <small>ایجاد: {new Date(task.created_at).toLocaleString("fa-IR")}</small>
                {task.error_code && <small>خطا: {task.error_code}</small>}
                {task.retry_of_task_id && <small dir="ltr">Retry root: {task.retry_of_task_id}</small>}
                {task.status === "completed" && <small>خروجی نیازمند بازبینی انسانی · وضعیت بازبینی: {task.review_status ?? "pending"}</small>}
              </div>
              <div className="ai-agent-row-actions">
                {task.status === "queued" && (
                  <>
                    <button type="button" disabled={busy} onClick={() => void runAction(() => executeAIAgentTask(task.id), "اجرای Task درخواست شد.")}>اجرای دستی</button>
                    <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void runAction(() => cancelAIAgentTask(task.id), "Task صف‌شده لغو شد.")}>لغو</button>
                  </>
                )}
                {task.status === "running" && !task.stop_requested_at && (
                  <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void runAction(
                    () => requestStopAIAgentTask(task.id, "درخواست توقف توسط مدیر از Autonomous Newsroom Control Center."),
                    "درخواست توقف Task ثبت شد؛ پاسخ دیررس ارائه‌دهنده دور ریخته می‌شود.",
                  )}>درخواست توقف</button>
                )}
                {task.status === "failed" && (
                  <button type="button" disabled={busy} onClick={() => void runAction(() => retryAIAgentTask(task.id), "Task جدید و مرتبط در صف اجرا قرار گرفت.")}>اجرای مجدد</button>
                )}
              </div>
            </article>
          ))}
          {tasks.length === 0 && <p className="news-empty">هنوز وظیفهٔ AI ثبت نشده است.</p>}
        </div>
      </section>

      {policyDraft && (
        <section className="newsroom-panel ai-emergency-stop-panel" aria-labelledby="ai-emergency-stop-title">
          <div className="newsroom-panel-heading">
            <div><span className="eyebrow">Incident response · Autonomous AI</span><h2 id="ai-emergency-stop-title">کلید توقف اضطراری سامانهٔ AI</h2></div>
            <span className={policyDraft.emergency_kill_switch ? "ai-emergency-badge active" : "ai-emergency-badge"}>
              {policyDraft.emergency_kill_switch ? "توقف اضطراری فعال" : "قفل اضطراری غیرفعال"}
            </span>
          </div>
          {policyDraft.emergency_kill_switch ? (
            <div className="ai-emergency-details">
              <strong>اجرای خودکار متوقف شده است.</strong>
              <p>{policyDraft.emergency_kill_reason}</p>
              <small>زمان فعال‌سازی: {policyDraft.emergency_kill_triggered_at ? new Date(policyDraft.emergency_kill_triggered_at).toLocaleString("fa-IR") : "—"}</small>
              <small>ثبت‌کننده: {policyDraft.emergency_kill_triggered_by_user_id ?? "—"}</small>
              <label>دلیل بازیابی و رفع قفل (حداقل ۲۰ نویسه)
                <textarea rows={2} minLength={20} maxLength={1000} value={recoveryReason} onChange={(event) => setRecoveryReason(event.target.value)} />
              </label>
              <button type="button" className="newsroom-primary-button" disabled={busy || recoveryReason.trim().length < 20} onClick={() => void recoverEmergencyStop()}>
                رفع قفل با ثبت ممیزی
              </button>
              <p className="tip-privacy-note">بازیابی قفل، AI را فعال نمی‌کند؛ سیاست پس از بازیابی روی خاموش / Level 0 باقی می‌ماند و فعال‌سازی نیازمند ذخیرهٔ جداگانهٔ سیاست AI است.</p>
            </div>
          ) : (
            <div className="ai-emergency-details">
              <p>این عمل ایجاد task جدید را متوقف می‌کند، صف منتظر را لغو می‌کند و taskهای در حال اجرا را برای توقف علامت می‌زند. خروجی مدلی که پس از توقف اضطراری برگردد دور ریخته می‌شود. فراخوانی شبکه‌ای آغازشده لزوماً همان لحظه قابل قطع نیست.</p>
              <label>علت فعال‌سازی توقف اضطراری (حداقل ۱۵ نویسه)
                <textarea rows={2} minLength={15} maxLength={1000} value={emergencyReason} onChange={(event) => setEmergencyReason(event.target.value)} />
              </label>
              <button type="button" className="ai-emergency-stop-button" disabled={busy || emergencyReason.trim().length < 15} onClick={() => void triggerEmergencyStop()}>
                توقف اضطراری AI
              </button>
            </div>
          )}
        </section>
      )}

      {policyDraft && (
        <section className="newsroom-panel">
          <div className="newsroom-panel-heading"><div><span className="eyebrow">Governance & budget</span><h2>سیاست دروازهٔ AI</h2></div><span className={policyDraft.ai_enabled ? "session-active" : "session-revoked"}>{policyDraft.ai_enabled ? "AI فعال" : "AI خاموش"}</span></div>
          <form className="ai-form-grid" onSubmit={savePolicy}>
            <label className="ai-inline-check"><input type="checkbox" checked={policyDraft.ai_enabled} onChange={(event) => setPolicyDraft({ ...policyDraft, ai_enabled: event.target.checked, autonomy_level: event.target.checked && policyDraft.autonomy_level === 0 ? 1 : policyDraft.autonomy_level })} /> اجازهٔ اجرای AI Gateway</label>
            <label>سطح خودمختاری<select value={policyDraft.autonomy_level} onChange={(event) => setPolicyDraft({ ...policyDraft, autonomy_level: Number(event.target.value), ai_enabled: Number(event.target.value) === 0 ? false : policyDraft.ai_enabled })}><option value={0}>Level 0 — خاموش</option><option value={1}>Level 1 — دستیار</option><option value={2}>Level 2 — گردش کار</option><option value={3}>Level 3 — تحریریه AI با تأیید انسان</option><option value={4} disabled>Level 4 — قفل تا policy مستقل انتشار</option><option value={5} disabled>Level 5 — قفل تا ارزیابی ایمنی</option></select></label>
            <label className="ai-inline-check"><input type="checkbox" checked={policyDraft.allow_paid_models} onChange={(event) => setPolicyDraft({ ...policyDraft, allow_paid_models: event.target.checked })} /> اجازهٔ مدل پولی (با بودجهٔ مصوب)</label>
            <label>سقف درخواست روزانه<input type="number" min={1} value={policyDraft.daily_request_limit} onChange={(event) => setPolicyDraft({ ...policyDraft, daily_request_limit: Number(event.target.value) })} /></label>
            <label>سقف توکن روزانه<input type="number" min={1} value={policyDraft.daily_token_limit} onChange={(event) => setPolicyDraft({ ...policyDraft, daily_token_limit: Number(event.target.value) })} /></label>
            <label>بودجه ماهانه USD<input type="number" min={0} step="0.01" value={policyDraft.monthly_budget_usd ?? ""} onChange={(event) => setPolicyDraft({ ...policyDraft, monthly_budget_usd: event.target.value === "" ? null : Number(event.target.value) })} /></label>
            <label>حداکثر خروجی tokens<input type="number" min={1} max={32768} value={policyDraft.max_output_tokens} onChange={(event) => setPolicyDraft({ ...policyDraft, max_output_tokens: Number(event.target.value) })} /></label>
            <label>مدل پیش‌فرض<select value={policyDraft.default_model_id ?? ""} onChange={(event) => setPolicyDraft({ ...policyDraft, default_model_id: event.target.value || null })}><option value="">بدون مدل</option>{models.map((model) => <option key={model.id} value={model.id}>{model.provider_slug} / {model.model_key} · {model.billing_tier}</option>)}</select></label>
            <label>مدل جایگزین<select value={policyDraft.fallback_model_id ?? ""} onChange={(event) => setPolicyDraft({ ...policyDraft, fallback_model_id: event.target.value || null })}><option value="">بدون fallback</option>{models.map((model) => <option key={model.id} value={model.id}>{model.provider_slug} / {model.model_key} · {model.billing_tier}</option>)}</select></label>
            <label className="full-span">Task routes (JSON: نام وظیفه به شناسهٔ مدل)
              <textarea rows={5} dir="ltr" value={routeJson} onChange={(event) => setRouteJson(event.target.value)} />
            </label>
            <button className="newsroom-primary-button" type="submit" disabled={busy}>ذخیره سیاست AI</button>
          </form>
          <p className="tip-privacy-note">Level 4 و Level 5 عمداً در رابط قفل هستند. انتشار خودکار خبر فعال نمی‌شود. فعال‌کردن AI فقط سیاست gateway را باز می‌کند؛ اجرای task هنوز نیازمند adapter/agent مجاز است.</p>
        </section>
      )}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading"><div><span className="eyebrow">Routing dry-run</span><h2>آزمایش مسیر انتخاب مدل</h2></div></div>
        <div className="ai-form-grid">
          <label>نوع task<input value={resolveTask} onChange={(event) => setResolveTask(event.target.value)} placeholder="draft" /></label>
          <button className="newsroom-primary-button" type="button" disabled={busy} onClick={testModelResolution}>بررسی مدل انتخاب‌شده</button>
        </div>
        <p className="tip-privacy-note">این ابزار فقط policy، provider و مدل مجاز را resolve می‌کند و هیچ درخواست خارجی یا هزینه‌ای ایجاد نمی‌کند.</p>
      </section>
    </main>
  );
}
