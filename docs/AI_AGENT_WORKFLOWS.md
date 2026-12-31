# Multi-agent AI workflows

## Overview

The AI workflow subsystem orchestrates a bounded directed acyclic graph (DAG) of registered newsroom agents. Workflow definitions are version-snapshotted into each run so later edits to a definition do not silently change work already in progress.

The first implementation intentionally supports model-only agents. Any agent definition with non-empty `allowed_tools` is rejected for workflow execution until a separate reviewed tool-execution boundary exists. This prevents a workflow node from inheriting arbitrary shell, network, filesystem or publishing authority.

## Definition model

A workflow contains 1–12 nodes. Each node has:

- A stable `node_key` unique within the definition.
- An existing, enabled agent slug and a supported task type.
- Zero or more `depends_on` node keys.
- A `requires_approval` flag controlling whether completed output can satisfy downstream dependencies.

The backend validates unique keys, known dependencies, self-dependencies and cycles using a topological traversal before accepting or starting a workflow. It also checks that the current user's role is allowed by every selected agent. Definitions are created, enabled, disabled and updated only by `super_admin`.

## Execution lifecycle

1. An authorized newsroom user submits content and a client-generated idempotency key.
2. The API checks the global AI policy and emergency kill switch, validates the enabled workflow definition and every agent, then encrypts the workflow input.
3. The run stores a snapshot of the node graph and a SHA-256 digest of the input. The uniqueness constraint is per requester and idempotency key.
4. The coordinator locks the run and schedules only dependency-ready nodes. Each node creates a normal AI task through the existing gateway; it does not bypass provider allow-lists, role checks, budgets, task leases or encrypted task storage.
5. The worker executes one task per poll. The coordinator observes task state and advances the DAG.
6. If a node requires approval, it remains in `awaiting_approval`. Dependent nodes do not start until the task review has an `approved` decision whose stored output digest matches the current task output digest.
7. A revision request moves the workflow to `needs_revision`; a rejection fails the run. Completed nodes and their task IDs remain visible in run status.
8. Cancellation marks queued tasks cancelled and requests cooperative stop for in-flight tasks. A global emergency stop also prevents further workflow advancement or task claims.

The independent reviewer inbox is `/admin/ai/reviews`. Reviewers must have `editor_in_chief`, `legal_reviewer` or `super_admin` role. A task requester cannot approve their own task. Review decisions are immutable; a second conflicting decision returns HTTP 409. The review record binds the decision to the exact output SHA-256 digest.

## Idempotency and concurrency

`POST /api/ai/workflows/{workflow_slug}/runs` accepts an idempotency key (16–128 allowed characters). Repeating the same key for the same requester, workflow and input digest returns the existing run. Reusing the key with a different workflow or input returns HTTP 409.

The database has unique constraints on:
- `(requested_by_user_id, idempotency_key)` for workflow runs.
- `(workflow_run_id, node_key)` for node runs.
- `task_id` for one-to-one node/task association.

The coordinator locks run/node records while advancing and uses idempotent status checks before queuing a node. Worker task leases and the existing per-task run-attempt constraints remain in force.

## API surface

| Method | Path | Authorization | Purpose |
|---|---|---|---|
| GET | `/api/ai/admin/workflows` | `super_admin` | List workflow definitions |
| POST | `/api/ai/admin/workflows` | `super_admin` | Create and validate a DAG definition |
| PATCH | `/api/ai/admin/workflows/{slug}` | `super_admin` | Edit or enable/disable a definition |
| DELETE | `/api/ai/admin/workflows/{slug}` | `super_admin` | Disable a definition without deleting run history |
| POST | `/api/ai/workflows/{slug}/runs` | AI task runner roles | Start an idempotent run |
| GET | `/api/ai/workflows/runs` | AI task runner roles | List the caller's runs (super admin can inspect all) |
| GET | `/api/ai/workflows/runs/{id}` | Run owner or super admin | Inspect workflow/node status |
| POST | `/api/ai/workflows/runs/{id}/cancel` | Run owner or super admin | Cancel the run |
| GET | `/api/ai/admin/review-inbox` | Independent reviewer roles | List completed outputs awaiting review |
| POST | `/api/ai/admin/tasks/{id}/review` | Independent reviewer roles | Record an immutable decision against the output digest |

The workflow editor and run status panel are part of the AI Model Control Center at `/admin/ai`.

## Explicit limitations

- Automatic workflow-level retry/backoff, task reassignment and resume after `needs_revision` are not implemented yet.
- Provider idempotency and ambiguous timeout reconciliation are not guaranteed. The current idempotency key deduplicates workflow creation, not the remote provider's side effects.
- The worker is a durable single-task poller with coordinator calls before and after each task. Production throughput, parallel worker saturation, PostgreSQL lock contention and crash/recovery SLOs need load testing.
- Workflows do not provide agent-to-agent tools, arbitrary web browsing, shell execution or automatic publishing.
- Workflow approval authorizes use of a result as an editorial draft input only. It does not create, submit, fact-check, legally clear or publish a news article.
