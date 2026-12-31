# Editorial and AI Performance Reporting

## Endpoint and access

`GET /api/performance/summary?days=30`

Allowed windows are 7–90 days. The admin interface is `/admin/performance`. API access is restricted to `editor_in_chief` and `super_admin`; the frontend navigation is only a convenience, and server-side role checks are authoritative.

### Immutable report snapshots

The manager can preserve a point-in-time copy of the current aggregate report:

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/performance/snapshots?days=30` | Calculate and save a 7/30/90-day report snapshot |
| GET | `/api/performance/snapshots?limit=20` | List recent snapshot metadata |
| GET | `/api/performance/snapshots/{snapshot_id}` | Retrieve and verify a saved snapshot |
| GET | `/api/performance/snapshots/compare?baseline_id=...&comparison_id=...` | Compare numeric KPIs from two verified snapshots with the same window |
| GET | `/api/performance/snapshots/{snapshot_id}/export.csv` | Download a digest-verified CSV of numeric KPIs and snapshot metadata |

A snapshot contains the full JSON report, window start, generation time, creator ID and SHA-256 digest. The digest is calculated over canonical UTF-8 JSON (sorted keys, compact separators) and verified every time a snapshot is loaded. A mismatch fails closed with HTTP 409. Creation is audit-logged. There are deliberately no update/delete endpoints: a saved report is append-only and cannot be silently rewritten when live articles, assignments or AI tasks later change.

The dashboard can save the currently selected reporting window, reopen a previously captured version and compare two saved snapshots with the same 7/30/90-day window. Comparison re-verifies both SHA-256 digests and returns baseline value, comparison value, absolute change and percentage change for shared numeric KPI paths. List-valued breakdowns (individual reporters/agents/task types) are intentionally excluded because a positional comparison would be unstable when roster membership or ordering changes. Percentage change is null when the baseline value is zero. Snapshot creation remains an explicit manager action. The CSV export includes snapshot metadata and numeric KPI paths only; dynamic reporter/agent row arrays and personal identifiers are excluded. Automatic nightly scheduling and retention policy remain separate operational work and are not implied by these endpoints.

The response contains four domains:

- Editorial totals and publication flow.
- Reporter metrics.
- Category-level section metrics and assignment throughput.
- AI task, provider-attempt and cost/token metrics.

## Metric definitions

### Editorial

- **Created**: news article records whose `created_at` is inside the selected window.
- **Published**: articles with a published version and `published_at` inside the window, excluding articles marked retracted at report time.
- **Retracted**: articles with a published version, a publication timestamp inside the window and a current retraction marker.
- **Corrected**: unique currently-published article IDs with a `correction_published` lifecycle event in the window. Correction rate is corrected unique IDs divided by published articles in the window.
- **Versions**: `news_versions` records created inside the window. Average versions per article is the number of such version records divided by distinct articles represented among those records.
- **Time to publish**: elapsed hours between the article's creation time and its current publication timestamp for articles published in the window. This uses the current article state and is not an immutable historical snapshot.
- **Scheduled timeliness**: published articles with a scheduled timestamp are compared with their actual publication timestamp. A later actual time counts as late; the delay is the positive difference in hours.
- **Assignment completion**: assignments created in the window form the cohort. Completion rate counts those currently marked completed, divided by the cohort size. Cancelled assignments are exposed separately and remain in the denominator. Current overdue means a non-terminal assignment with a due timestamp earlier than report generation time.

### Human staff and section attribution

Reporter attribution comes from the article's author ID. Display labels use the reporter profile display name when one exists; otherwise the internal report falls back to the account email. Assignment throughput is attributed to the assigned staff member.

The database has category hierarchy and category ownership, but no independent department entity. The “section” breakdown therefore uses the article's category, not an inferred department/team structure.

### AI agents

- Task status totals are based on tasks created during the selected window and their current status.
- Task success rate is completed tasks divided by terminal tasks (completed + failed + cancelled). Queued and running tasks are excluded from the denominator.
- Average attempts is based on the task's recorded attempt count.
- Provider attempts, tokens, cost and latency come from usage rows joined to tasks through the task correlation ID. Usage is not attributed to an agent by guessing from actor, model or task-type alone.
- Provider success/failure counts use usage status. Estimated cost reflects configured model pricing and measured token counts, not a reconciled provider invoice.

## Interpretation and limitations

These are operational throughput and process indicators, not a content-quality score. A correction rate is not proof of journalist error; corrections can be editorial improvements, updates or source revisions. Article creation and publication counts can be affected by drafts, corrections and retractions. The reporting query uses present article state, so historic reports may change when an article is later retracted or its current publication timestamp is changed.

The endpoint does not claim to measure fact-checking quality, legal risk, reader trust, accuracy, originality, editorial fairness or subjective prose quality. Such dimensions need validated rubrics, independent review records and/or reader research before they can be responsibly quantified.
