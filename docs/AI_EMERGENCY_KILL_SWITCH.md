# Autonomous AI Emergency Kill Switch

## Administrative endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/ai/admin/emergency-stop` | Latch emergency AI stop with a mandatory reason. |
| POST | `/api/ai/admin/emergency-stop/recover` | Clear the latch with explicit recovery confirmation and an audit reason. |
| GET | `/api/ai/admin/policy` | Read current latch state, reason, actor and timestamps. |

Only `super_admin` can activate or recover the switch. The frontend is not a security boundary: policy, task creation, queue reservation, provider-attempt and worker-claim paths enforce the latch server-side.

## Activation behaviour

1. Locks the global policy row and records actor, timestamp and mandatory reason.
2. Prevents new agent tasks, model resolution and new provider reservations.
3. Cancels queued tasks with `emergency_kill_switch` and stores the reason and timestamp.
4. Marks already-running tasks for cooperative stop. When the provider call returns, the task result is discarded, the task is finalized as cancelled and the run/usage record is marked failed while retaining observed token and estimated cost data.
5. The AI worker declines to claim new queued tasks while the latch is active.
6. Activation, per-task cancellation and recovery are audit logged.

An already-started outbound provider request cannot always be forcibly terminated by the application transport. The switch prevents subsequent attempts and discards returned content; provider-side billing may still accrue for a request already accepted. Recovery therefore must include checking provider activity and outstanding executions.

## Recovery

Recovery requires the exact confirmation `RESUME_AUTONOMOUS_AI` and a reason of at least 20 characters. It only clears the emergency latch. It deliberately leaves `ai_enabled=false` and `autonomy_level=0`; a separate normal policy update is required to re-enable AI. Cancelled tasks are not automatically replayed.

## Verification

Automated tests cover role denial, queue cancellation, running-task stop markers, denial of new tasks, explicit recovery, safe post-recovery defaults, and discarding an already-returned result. SQLite and PostgreSQL migration upgrade/downgrade must both pass before accepting the feature.

This mechanism stops autonomous AI tasks and provider execution, not the human newsroom, editorial publication workflows, reader services or public news delivery.
