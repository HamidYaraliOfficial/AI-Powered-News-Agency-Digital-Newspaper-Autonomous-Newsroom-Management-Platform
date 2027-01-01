# AI Model Gateway, Supervised Agents and Execution Worker

## Status and default posture

The repository includes an initial AI provider registry, model catalog, policy API, provider adapters, durable task records and a separate queue worker. This is an execution foundation, not a fully autonomous newsroom.

Safe defaults:
- AI is disabled until a super administrator changes the global policy.
- Autonomy level starts at 0.
- Paid models are disabled.
- A model with unknown billing or unconfirmed commercial permission cannot execute.
- Provider records and model records are disabled unless explicitly activated.
- Agent outputs are always marked as requiring human review.
- No agent can approve, schedule, publish, retract or change the workflow state of a news article.
- The built-in agents have no tools; no browser, external search, shell, direct database or private tip/source access is provided.

## Separate encryption domains

Five independent Fernet keys are required for the protected data classes:
- \`TIP_PII_ENCRYPTION_KEY\`: confidential tip identity and content.
- \`MFA_ENCRYPTION_KEY\`: authenticator secrets.
- \`AI_PROVIDER_ENCRYPTION_KEY\`: provider API credentials.
- \`AI_TASK_ENCRYPTION_KEY\`: agent system prompts, task inputs and task outputs.

Generate each key independently using \`Fernet.generate_key()\`. Keep the values in a deployment secret manager or local \`.env\`; never add them to GitHub. Losing a key without a re-encryption/backup plan makes the protected values unreadable. Key rotation and envelope-key management remain production work.

Provider credentials are never included in API responses. List/detail responses return only a boolean indicating whether a credential is present. Audit records record that a credential was added/rotated, never its value or ciphertext.

## Provider adapters and outbound restrictions

Implemented adapter formats:
- OpenAI-compatible Chat Completions.
- Anthropic Messages.
- Gemini GenerateContent.
- Ollama Chat.

Cloud provider URLs must use HTTPS and an explicitly approved hostname. Local Ollama is restricted to loopback or \`host.docker.internal\` and approved local ports. Credentials cannot be embedded in the URL. The HTTP client disables redirects and environment proxy inheritance and uses bounded request timeouts/connections.

The current allowlist is intentionally narrow. To add a provider, review its official endpoint and authentication contract, add an exact hostname, test its adapter with mocked requests, and document the outbound security implications. Arbitrary user-supplied hosts are not accepted.

## Provider/model configuration flow

1. A super administrator opens \`/admin/ai\`.
2. Register a provider, exact allowed base URL and API credential (or a local Ollama endpoint).
3. Register the model key exactly as expected by that provider.
4. Record context size, capabilities, supported task types, billing tier, license name, commercial-use permission and token pricing.
5. Keep the provider and model disabled until validated.
6. Enable the provider/model after the configuration and access policy are reviewed.
7. Set model routing for allowed task types and save global request/token/budget limits.
8. Keep paid models disabled unless an explicit approved budget and correct pricing are entered.

A model cannot execute when:
- billing tier is \`unknown\`;
- commercial-use permission is not explicitly \`true\`;
- its provider or model is disabled;
- it does not support the requested task type;
- the provider credential is missing or cannot be decrypted;
- the model context cannot fit the input plus output budget;
- the daily request/token or monthly cost budget would be exceeded.

Free-only mode is not inferred from a marketing label. An administrator must record a verified \`free\` billing tier and explicit commercial permission. The system does not autonomously verify a provider's terms or free-tier availability.

## Built-in supervised agent catalog

The first built-in definitions are:
- \`reporter-assistant\`: draft from user-supplied material.
- \`copy-editor\`: edit for grammar and clarity without changing facts.
- \`summarizer\`: faithful summary with claims requiring checking.
- \`headline-editor\`: non-sensational headline options.
- \`claim-extractor\`: extract checkable claims; never decide truth.
- \`seo-assistant\`: metadata based only on supplied article content.
- `comment-moderator`: supervised comment triage; categorizes possible concerns and suggests a human review path, but never makes or executes moderation decisions. It is visible only to section editors, editors-in-chief and super administrators.

Instructions are encrypted at rest and have a prompt version. Agents are role-scoped and task-scoped. The initial \`allowed_tools\` arrays are empty.

The `comment-moderator` is a standalone task type (`comment_moderation`), not a node type in multi-agent DAG workflows. It receives only the explicitly submitted comment and limited case context. Its output remains a normal encrypted AI task requiring a human review record. It has no direct route to comment moderation APIs, user suspension endpoints or the comment database. A moderator must independently inspect the original comment and reports before changing any status.

Source material and user instructions are treated as untrusted data. Prompt instructions tell agents to ignore commands embedded in source text, avoid fabricated sources/quotes/dates/numbers and mark uncertain claims for human verification. These controls reduce prompt-injection risk but do not prove that model output is reliable; human reviewers remain mandatory.

## Queue and worker lifecycle

~~~text
Authenticated user
  |
  | POST /api/ai/tasks
  v
Queued task (encrypted input + digest + correlation ID)
  |
  | worker claims with SELECT FOR UPDATE SKIP LOCKED
  v
Running task + time-limited lease
  |
  | policy/model/context/budget checks
  | reserve usage record and execution attempt
  v
Provider adapter (bounded timeout, redirects disabled)
  |
  | encrypt output + digest + tokens + cost + latency
  v
Completed task — requires_human_review = true
~~~

If a worker dies after claiming a task, the lease expires. The next poll marks the task failed with \`worker_lease_expired\`, closes any still-reserved usage record and running attempt, and writes an audit event. It does not silently requeue an unknown/possibly completed provider request, preventing duplicate charges and duplicate execution.

The Docker Compose \`ai-worker\` service starts only after the API reports \`/health/ready\`; the API applies Alembic migrations before that endpoint is served. Multiple worker replicas use row locking with \`SKIP LOCKED\` to avoid claiming the same queued row. Worker polling interval and lease length are environment-configurable.

The worker makes a provider request only after policy and budget checks succeed. Usage rows are reserved before the network call and reconciled with observed token usage on completion. If usage fields are absent from a provider response, token estimation is used for output accounting; estimated costs are not a provider invoice.

## Human review and news CMS hand-off

The agent task UI supports task creation, status/run history, output inspection and cancellation. The Compose worker automatically consumes queued tasks when the global AI policy allows execution; an explicit execution endpoint remains available for development/manual operation. A completed output can be converted into a new CMS draft only after the user supplies a title, slug and summary. That conversion:
- creates a new draft owned by the current user;
- does not attach or validate a source;
- does not submit the article;
- does not fact-check or legally clear the story;
- does not approve or publish it.

The reporter/editor must add a source for the current version, check facts and attributions, pass the legal review when risk requires it, and obtain independent editorial approval before publication.

## Multi-agent workflow orchestration

See [AI_AGENT_WORKFLOWS.md](AI_AGENT_WORKFLOWS.md) for the DAG schema, cycle detection, idempotency, node approval gates, reviewer separation, routes and production limits. The workflow editor is available in the AI Model Control Center at `/admin/ai`; the independent task-review inbox is `/admin/ai/reviews`.

The orchestrator uses the existing gateway and task worker and blocks agents with unreviewed tools. A completed node requiring approval cannot satisfy downstream dependencies until an independent reviewer approves the exact output digest. Workflow approval is not article approval and never publishes content.

## Per-agent model assignment and budget ceilings

Each agent definition can pin a specific enabled model through `assigned_model_id`. When no model is assigned, the agent inherits the global task route/default model. Assignment is validated against every supported task, provider/model enablement, billing tier, the global paid-model switch and explicit commercial-use permission. An assigned model that does not support one of the agent's declared task types is rejected.

When a task is queued, its resolved `selected_model_id` is persisted on the task row. This applies to normal tasks, manual retries and DAG workflow nodes. The worker revalidates the pinned model at execution time; a model disabled or disallowed after queueing causes a fail-closed error rather than silently switching the task to a different primary model. The configured global fallback model remains a separate, policy-validated fallback.

Each agent may also define optional `daily_request_limit`, `daily_token_limit` and `monthly_budget_usd` fields. An unset value inherits the global gateway ceiling; a set value adds a stricter agent-specific ceiling. The global and per-agent limits are both enforced before each provider request is reserved. Usage accounting includes reserved/in-flight requests so concurrent workers cannot oversubscribe the same allowance while the global policy row lock serializes reservations. A zero monthly budget is valid and prevents non-zero estimated spend; free models remain usable when their verified cost is zero.

The Control Center exposes the assigned model and three optional budget fields. Changing an agent's model or task compatibility revalidates the binding. Existing queued tasks keep their previously selected model ID and do not silently follow later agent configuration changes.

## Manual retry of failed tasks

A failed standalone task can be retried through `POST /api/ai/tasks/{task_id}/retry`. Retry creates a new task row linked to the root task using `retry_of_task_id`; it never overwrites the failed task, output, error, or run history. The original owner remains the execution identity, while the retrying actor is recorded in the audit event.

The endpoint rechecks task ownership, the original owner's active status and role eligibility, agent enablement/task support, the global AI policy/emergency stop, the stored encrypted-input digest and current model route. It rejects workflow-node tasks because their lifecycle belongs to the workflow-run coordinator. A maximum of three manual retries is enforced per root task, with an additional per-user/client request limit. Every new task still requires human review and cannot publish automatically. Provider budget is checked again by the normal execution reservation path before any provider call.

## Individual task stop requests

The task owner or an authorized `super_admin` can request a cooperative stop for a running task through `POST /api/ai/tasks/{task_id}/stop`, with a non-empty audit reason. The task records `stop_source=task_control`; the request and finalization are written to the audit log. When the provider call returns, the worker observes the stop flag, discards the generated text and digest, marks the task as cancelled with `task_stop_requested`, and preserves actual provider usage/cost metadata where available.

This is not a guaranteed transport-level cancellation of an already-started provider HTTP request. The provider may finish processing and bill the request before the newsroom worker discards the result. A workflow cancellation retains its distinct `workflow_cancelled` state and audit event, while the global emergency kill switch remains separately identifiable. Repeated stop requests are idempotent while the task remains in the running state.

## API surface

| Method | Path | Purpose |
|---|---|---|
| GET/POST | /api/ai/admin/providers | List/register providers (super_admin) |
| PATCH | /api/ai/admin/providers/{id} | Change provider metadata/state |
| POST | /api/ai/admin/providers/{id}/credential | Rotate encrypted provider credential |
| GET/POST | /api/ai/admin/models | List/register models |
| PATCH | /api/ai/admin/models/{id} | Update model metadata/state |
| GET/PATCH | /api/ai/admin/policy | Read/update global execution policy |
| GET | /api/ai/admin/resolve-model | Dry-run task/model routing |
| GET | /api/ai/admin/usage | Usage and budget aggregates |
| GET | /api/ai/admin/agents | List all registered agents, including disabled definitions (super_admin) |
| POST | /api/ai/admin/agents | Create a custom agent; new agents default to disabled |
| PATCH | /api/ai/admin/agents/{slug} | Update prompt, task/role scope, model assignment, budgets or enabled state |
| DELETE | /api/ai/admin/agents/{slug} | Soft-deactivate an agent; preserve its definition and task history |
| GET | /api/ai/agents | List enabled agents allowed for the caller's active roles |
| POST | /api/ai/tasks | Create a queued task |
| GET | /api/ai/tasks | List the caller's tasks (super_admin can list all) |
| GET | /api/ai/tasks/{id} | Inspect an owned task |
| POST | /api/ai/tasks/{id}/retry | Create a bounded retry task from a failed standalone task |
| POST | /api/ai/tasks/{id}/execute | Explicitly execute a queued task |
| POST | /api/ai/tasks/{id}/cancel | Cancel a queued task |
| POST | /api/ai/tasks/{id}/stop | Request cooperative stop for a running task |


The independent worker uses the same server-side execution service and does not expose a public worker-control endpoint.


### Agent registry administration and current capability boundary

The agent registry is managed from the **Autonomous Newsroom Control Center** at `/admin/ai`. The control center supports creating an agent, editing its prompt and metadata, assigning supported task types and newsroom roles, assigning an enabled compatible model, setting per-agent daily request/token and monthly budget ceilings, enabling/disabling it, and soft-deactivating it. The newsroom task surface is `/newsroom/ai`.

- New custom agents are created disabled. An administrator must explicitly enable them after checking their task and role scope.
- System prompts are encrypted with `AI_TASK_ENCRYPTION_KEY`; prompt text is never returned in the agent-definition response. Replacing a prompt increments its version. Administrative changes are audit logged.
- Agent model assignment is checked against provider/model enablement, task compatibility, billing tier, the global paid-model policy and commercial-use permission. A queued task pins the selected model and the worker revalidates it before execution.
- Deactivation is a soft operation: it prevents new task selection while retaining the registry row and historical task references.
- **Tools and Internet access are not currently available to agents.** The API rejects non-empty `allowed_tools` with HTTP 422. Agents receive only supplied task material and have no browser, search, shell, filesystem, direct database or private-source access. Do not configure or advertise an Internet/tool policy as operational until a separately reviewed sandbox, egress allowlist, per-tool authorization, audit trail and kill-switch enforcement are implemented and tested.
- This is intentionally more restrictive than a configurable tool system. It prevents the control panel from granting capabilities that the runtime does not safely enforce.

The registry CRUD and encrypted-prompt lifecycle are covered by `backend/tests/test_ai_agents.py`, including custom-agent creation, disabled-by-default behavior, prompt versioning, updates and soft deactivation. Full browser acceptance and a production concurrency/security review remain separate release gates.

## Limitations and production requirements

- The task worker now coordinates bounded multi-agent DAG workflows with cycle detection, idempotent run creation, dependency gating and a separate human review inbox. Automatic workflow retries, reassignment, provider-side idempotency and production-scale parallel execution remain open.
- Provider connection health checks, real provider contract verification, provider-specific rate-limit handling, cost reconciliation against invoices and load/concurrency tests on PostgreSQL remain open.
- No vector memory, RAG, knowledge graph, automated web research, source archival or media verification is included in this initial agent slice.
- The task UI can surface sensitive article material to the provider configured by the administrator. Operators must assess data-processing agreements, retention, region and privacy requirements before sending content.
- Secrets require production secret-manager integration, rotation/backup and access review.
- The API currently executes one request per worker loop. Throughput, queue depth, retries and failure SLOs need operational monitoring before production scale.
- AI provider outage must not affect public news reading or human editorial publishing.
