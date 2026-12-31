from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import io
import hashlib
import hmac
import json
from statistics import mean

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    AIUsageRecord, AIAgentDefinition, AIAgentTask, NewsArticle,
    NewsAssignment, NewsCategory, NewsLifecycleEvent, NewsVersion,
    EditorialPerformanceSnapshot, ReporterProfile, User, utc_now,
)
from app.schemas import (
    AIAgentPerformanceMetric, AIPerformanceKPI, AITaskTypePerformanceMetric,
    AssignmentStaffPerformanceMetric, EditorialPerformanceKPI,
    EditorialPerformanceSummary, NewsSectionPerformanceMetric,
    ReporterPerformanceMetric, EditorialPerformanceSnapshotListItem,
    EditorialPerformanceSnapshotResponse, EditorialPerformanceMetricDelta,
    EditorialPerformanceSnapshotComparisonResponse,
)


router = APIRouter(prefix="/api/performance", tags=["editorial-performance"])
PERFORMANCE_ROLES = ("editor_in_chief", "super_admin")
TERMINAL_ASSIGNMENT_STATES = {"completed", "cancelled"}


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _hours(start: datetime | None, end: datetime | None) -> float | None:
    left, right = _utc(start), _utc(end)
    if left is None or right is None:
        return None
    return max(0.0, (right - left).total_seconds() / 3600.0)


def _average(values: list[float]) -> float | None:
    return round(mean(values), 2) if values else None


def _rate(numerator: int, denominator: int) -> float | None:
    return round(100.0 * numerator / denominator, 2) if denominator else None


def _money(value: float | None) -> float:
    return round(float(value or 0), 6)


def _staff_names(db: Session, user_ids: set[str]) -> dict[str, str]:
    if not user_ids:
        return {}
    labels = {
        row.id: row.email
        for row in db.scalars(select(User).where(User.id.in_(user_ids))).all()
    }
    for profile in db.scalars(
        select(ReporterProfile).where(ReporterProfile.user_id.in_(user_ids))
    ).all():
        if profile.display_name.strip():
            labels[profile.user_id] = profile.display_name
    return labels


@router.get("/summary", response_model=EditorialPerformanceSummary)
def get_editorial_performance_summary(
    days: int = Query(default=30, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PERFORMANCE_ROLES)),
) -> EditorialPerformanceSummary:
    now = utc_now()
    start = now - timedelta(days=days)

    # Select metadata only; article bodies and private editorial notes are not returned.
    article_rows = db.execute(
        select(
            NewsArticle.id, NewsArticle.author_user_id, NewsArticle.category_id,
            NewsArticle.created_at, NewsArticle.published_at, NewsArticle.scheduled_publish_at,
            NewsArticle.published_version_number, NewsArticle.retracted_at,
        ).where(or_(NewsArticle.created_at >= start, NewsArticle.published_at >= start))
    ).all()
    created_rows = [
        row for row in article_rows
        if _utc(row.created_at) is not None and _utc(row.created_at) >= start
    ]
    published_rows = [
        row for row in article_rows
        if row.published_version_number is not None
        and row.published_at is not None
        and _utc(row.published_at) >= start
        and row.retracted_at is None
    ]
    retracted_rows = [
        row for row in article_rows
        if row.published_version_number is not None
        and row.published_at is not None
        and _utc(row.published_at) >= start
        and row.retracted_at is not None
    ]
    published_ids = {row.id for row in published_rows}

    version_rows = db.execute(
        select(NewsVersion.article_id, NewsArticle.author_user_id, NewsArticle.category_id)
        .join(NewsArticle, NewsArticle.id == NewsVersion.article_id)
        .where(NewsVersion.created_at >= start)
    ).all()
    correction_rows = db.execute(
        select(NewsLifecycleEvent.article_id, NewsArticle.author_user_id, NewsArticle.category_id)
        .join(NewsArticle, NewsArticle.id == NewsLifecycleEvent.article_id)
        .where(
            NewsLifecycleEvent.event_type == "correction_published",
            NewsLifecycleEvent.created_at >= start,
        )
    ).all()
    corrected_published_ids = {
        row.article_id for row in correction_rows if row.article_id in published_ids
    }

    assignment_rows = db.scalars(
        select(NewsAssignment).where(
            or_(
                NewsAssignment.created_at >= start,
                NewsAssignment.completed_at >= start,
                and_(
                    NewsAssignment.status.notin_(tuple(TERMINAL_ASSIGNMENT_STATES)),
                    NewsAssignment.due_at.is_not(None),
                    NewsAssignment.due_at < now,
                ),
            )
        )
    ).all()
    assignment_created_in_window = [
        item for item in assignment_rows if _utc(item.created_at) >= start
    ]
    assignment_completed_in_window = [
        item for item in assignment_rows
        if item.completed_at is not None and _utc(item.completed_at) >= start
    ]
    overdue_ids = {
        item.id for item in assignment_rows
        if item.status not in TERMINAL_ASSIGNMENT_STATES
        and item.due_at is not None and _utc(item.due_at) < now
    }
    completed_cohort = [
        item for item in assignment_created_in_window if item.status == "completed"
    ]
    cancelled_cohort = [
        item for item in assignment_created_in_window if item.status == "cancelled"
    ]
    assignment_completion_hours = [
        duration for item in assignment_completed_in_window
        if (duration := _hours(item.created_at, item.completed_at)) is not None
    ]

    category_names = {
        row.id: row.name for row in db.scalars(select(NewsCategory)).all()
    }
    category_acc = defaultdict(lambda: {
        "created": 0, "published": 0, "corrected": set(),
        "versions": 0, "publish_hours": [],
    })
    reporter_acc = defaultdict(lambda: {
        "created": 0, "published": 0, "corrected": set(),
        "versions": 0, "publish_hours": [],
    })
    staff_acc = defaultdict(lambda: {
        "created": 0, "completed": 0, "cancelled": 0,
        "overdue": 0, "completion_hours": [],
    })
    staff_ids: set[str] = set()

    for row in created_rows:
        reporter_acc[row.author_user_id]["created"] += 1
        category_acc[row.category_id]["created"] += 1
        staff_ids.add(row.author_user_id)
    for row in published_rows:
        reporter_acc[row.author_user_id]["published"] += 1
        category_acc[row.category_id]["published"] += 1
        duration = _hours(row.created_at, row.published_at)
        if duration is not None:
            reporter_acc[row.author_user_id]["publish_hours"].append(duration)
            category_acc[row.category_id]["publish_hours"].append(duration)
    for row in version_rows:
        reporter_acc[row.author_user_id]["versions"] += 1
        category_acc[row.category_id]["versions"] += 1
        staff_ids.add(row.author_user_id)
    for row in correction_rows:
        if row.article_id in published_ids:
            reporter_acc[row.author_user_id]["corrected"].add(row.article_id)
            category_acc[row.category_id]["corrected"].add(row.article_id)
            staff_ids.add(row.author_user_id)

    for assignment in assignment_rows:
        staff_ids.add(assignment.assigned_to_user_id)
        metrics = staff_acc[assignment.assigned_to_user_id]
        if _utc(assignment.created_at) >= start:
            metrics["created"] += 1
            if assignment.status == "cancelled":
                metrics["cancelled"] += 1
        if assignment.completed_at is not None and _utc(assignment.completed_at) >= start:
            metrics["completed"] += 1
            duration = _hours(assignment.created_at, assignment.completed_at)
            if duration is not None:
                metrics["completion_hours"].append(duration)
        if assignment.id in overdue_ids:
            metrics["overdue"] += 1

    labels = _staff_names(db, staff_ids)
    reporters = [
        ReporterPerformanceMetric(
            user_id=user_id, display_name=labels.get(user_id, "کاربر نامشخص"),
            articles_created=metrics["created"], articles_published=metrics["published"],
            corrected_published_articles=len(metrics["corrected"]),
            versions_created=metrics["versions"],
            average_hours_to_publish=_average(metrics["publish_hours"]),
            assignments_created=staff_acc[user_id]["created"],
            assignments_completed_in_window=staff_acc[user_id]["completed"],
            assignments_overdue=staff_acc[user_id]["overdue"],
        )
        for user_id, metrics in reporter_acc.items()
    ]
    reporters.sort(key=lambda item: (-item.articles_published, -item.articles_created, item.display_name))

    sections = [
        NewsSectionPerformanceMetric(
            category_id=category_id,
            category_name=category_names.get(category_id, "بدون دسته‌بندی"),
            articles_created=metrics["created"], articles_published=metrics["published"],
            corrected_published_articles=len(metrics["corrected"]),
            versions_created=metrics["versions"],
            average_hours_to_publish=_average(metrics["publish_hours"]),
        )
        for category_id, metrics in category_acc.items()
    ]
    sections.sort(key=lambda item: (-item.articles_published, -item.articles_created, item.category_name))

    assignments_by_staff = [
        AssignmentStaffPerformanceMetric(
            user_id=user_id, display_name=labels.get(user_id, "کاربر نامشخص"),
            assignments_created=metrics["created"],
            assignments_completed_in_window=metrics["completed"],
            assignments_overdue_now=metrics["overdue"],
            average_completion_hours=_average(metrics["completion_hours"]),
        )
        for user_id, metrics in staff_acc.items()
    ]
    assignments_by_staff.sort(key=lambda item: (-item.assignments_completed_in_window, item.display_name))

    scheduled_rows = [row for row in published_rows if row.scheduled_publish_at is not None]
    schedule_delays = [
        _hours(row.scheduled_publish_at, row.published_at) or 0.0
        for row in scheduled_rows
        if _utc(row.published_at) > _utc(row.scheduled_publish_at)
    ]
    schedule_on_time = len(scheduled_rows) - len(schedule_delays)

    # Provider usage links to an agent through the task's unique correlation_id.
    task_rows = db.execute(
        select(
            AIAgentTask.task_type, AIAgentTask.status, AIAgentTask.attempts,
            AIAgentTask.requires_human_review, AIAgentTask.correlation_id,
            AIAgentDefinition.slug, AIAgentDefinition.display_name,
        )
        .join(AIAgentDefinition, AIAgentDefinition.id == AIAgentTask.agent_id)
        .where(AIAgentTask.created_at >= start)
    ).all()
    agent_acc = defaultdict(lambda: {
        "display_name": "", "total": 0, "queued": 0, "running": 0,
        "completed": 0, "failed": 0, "cancelled": 0,
        "attempts": [], "human_review": 0, "provider_attempts": 0,
        "input_tokens": 0, "output_tokens": 0, "cost": 0.0, "latencies": [],
    })
    for task in task_rows:
        metrics = agent_acc[task.slug]
        metrics["display_name"] = task.display_name
        metrics["total"] += 1
        metrics[task.status] = metrics.get(task.status, 0) + 1
        metrics["attempts"].append(float(task.attempts))
        if task.requires_human_review:
            metrics["human_review"] += 1

    usage_rows = db.execute(
        select(
            AIAgentDefinition.slug, AIUsageRecord.task_type, AIUsageRecord.status,
            AIUsageRecord.input_tokens, AIUsageRecord.output_tokens,
            AIUsageRecord.estimated_cost_usd, AIUsageRecord.latency_ms,
        )
        .join(AIAgentTask, AIUsageRecord.request_id == AIAgentTask.correlation_id)
        .join(AIAgentDefinition, AIAgentDefinition.id == AIAgentTask.agent_id)
        .where(AIUsageRecord.created_at >= start)
    ).all()
    usage_acc = defaultdict(lambda: {
        "attempts": 0, "succeeded": 0, "failed": 0, "input_tokens": 0,
        "output_tokens": 0, "cost": 0.0, "latencies": [],
    })
    for usage in usage_rows:
        agent_metrics = agent_acc[usage.slug]
        agent_metrics["provider_attempts"] += 1
        agent_metrics["input_tokens"] += usage.input_tokens
        agent_metrics["output_tokens"] += usage.output_tokens
        agent_metrics["cost"] += float(usage.estimated_cost_usd or 0)
        if usage.latency_ms is not None:
            agent_metrics["latencies"].append(float(usage.latency_ms))
        task_metrics = usage_acc[usage.task_type]
        task_metrics["attempts"] += 1
        if usage.status == "succeeded":
            task_metrics["succeeded"] += 1
        elif usage.status == "failed":
            task_metrics["failed"] += 1
        task_metrics["input_tokens"] += usage.input_tokens
        task_metrics["output_tokens"] += usage.output_tokens
        task_metrics["cost"] += float(usage.estimated_cost_usd or 0)
        if usage.latency_ms is not None:
            task_metrics["latencies"].append(float(usage.latency_ms))

    agent_metrics_list = []
    for slug, metrics in agent_acc.items():
        terminal = metrics["completed"] + metrics["failed"] + metrics["cancelled"]
        agent_metrics_list.append(
            AIAgentPerformanceMetric(
                agent_slug=slug, display_name=metrics["display_name"] or slug,
                tasks_total=metrics["total"], tasks_queued=metrics["queued"],
                tasks_running=metrics["running"], tasks_completed=metrics["completed"],
                tasks_failed=metrics["failed"], tasks_cancelled=metrics["cancelled"],
                success_rate=_rate(metrics["completed"], terminal),
                average_attempts=_average(metrics["attempts"]),
                tasks_requiring_human_review=metrics["human_review"],
                provider_attempts=metrics["provider_attempts"],
                input_tokens=metrics["input_tokens"], output_tokens=metrics["output_tokens"],
                estimated_cost_usd=_money(metrics["cost"]),
                average_latency_ms=_average(metrics["latencies"]),
            )
        )
    agent_metrics_list.sort(key=lambda item: (-item.tasks_total, item.agent_slug))

    task_type_metrics = [
        AITaskTypePerformanceMetric(
            task_type=task_type, provider_attempts=metrics["attempts"],
            successful_attempts=metrics["succeeded"], failed_attempts=metrics["failed"],
            input_tokens=metrics["input_tokens"], output_tokens=metrics["output_tokens"],
            estimated_cost_usd=_money(metrics["cost"]),
            average_latency_ms=_average(metrics["latencies"]),
        )
        for task_type, metrics in usage_acc.items()
    ]
    task_type_metrics.sort(key=lambda item: (-item.provider_attempts, item.task_type))

    total_tasks = len(task_rows)
    completed_tasks = sum(1 for row in task_rows if row.status == "completed")
    failed_tasks = sum(1 for row in task_rows if row.status == "failed")
    cancelled_tasks = sum(1 for row in task_rows if row.status == "cancelled")
    terminal_tasks = completed_tasks + failed_tasks + cancelled_tasks
    usage_attempts = len(usage_rows)
    ai = AIPerformanceKPI(
        tasks_total=total_tasks,
        tasks_queued=sum(1 for row in task_rows if row.status == "queued"),
        tasks_running=sum(1 for row in task_rows if row.status == "running"),
        tasks_completed=completed_tasks, tasks_failed=failed_tasks,
        tasks_cancelled=cancelled_tasks,
        task_success_rate=_rate(completed_tasks, terminal_tasks),
        average_attempts_per_task=_average([float(row.attempts) for row in task_rows]),
        tasks_requiring_human_review=sum(1 for row in task_rows if row.requires_human_review),
        provider_attempts=usage_attempts,
        successful_provider_attempts=sum(1 for row in usage_rows if row.status == "succeeded"),
        failed_provider_attempts=sum(1 for row in usage_rows if row.status == "failed"),
        input_tokens=sum(row.input_tokens for row in usage_rows),
        output_tokens=sum(row.output_tokens for row in usage_rows),
        estimated_cost_usd=_money(sum(float(row.estimated_cost_usd or 0) for row in usage_rows)),
        average_latency_ms=_average([float(row.latency_ms) for row in usage_rows if row.latency_ms is not None]),
        by_agent=agent_metrics_list, by_task_type=task_type_metrics,
    )

    total_created = len(created_rows)
    total_published = len(published_rows)
    assignment_cohort_count = len(assignment_created_in_window)
    editorial = EditorialPerformanceKPI(
        articles_created=total_created, articles_published=total_published,
        published_articles_retracted=len(retracted_rows),
        corrected_published_articles=len(corrected_published_ids),
        correction_rate=_rate(len(corrected_published_ids), total_published),
        versions_created=len(version_rows),
        average_versions_per_article=(
            round(len(version_rows) / len({row.article_id for row in version_rows}), 2)
            if version_rows else None
        ),
        average_hours_to_publish=_average([
            duration for row in published_rows
            if (duration := _hours(row.created_at, row.published_at)) is not None
        ]),
        scheduled_articles_published=len(scheduled_rows),
        scheduled_publish_late=len(schedule_delays),
        scheduled_on_time_rate=_rate(schedule_on_time, len(scheduled_rows)),
        average_schedule_delay_hours=_average(schedule_delays),
        assignments_created=assignment_cohort_count,
        assignments_completed_in_window=len(assignment_completed_in_window),
        assignments_cancelled_in_window=len(cancelled_cohort),
        assignments_overdue_now=len(overdue_ids),
        assignment_completion_rate=_rate(len(completed_cohort), assignment_cohort_count),
        average_assignment_completion_hours=_average(assignment_completion_hours),
    )

    return EditorialPerformanceSummary(
        window_days=days, window_start=start, generated_at=now,
        editorial=editorial, reporters=reporters, sections=sections,
        assignments_by_staff=assignments_by_staff, ai=ai,
    )



def _snapshot_list_item(snapshot: EditorialPerformanceSnapshot) -> EditorialPerformanceSnapshotListItem:
    return EditorialPerformanceSnapshotListItem(
        id=snapshot.id,
        window_days=snapshot.window_days,
        window_start=snapshot.window_start,
        generated_at=snapshot.generated_at,
        created_by_user_id=snapshot.created_by_user_id,
        metrics_digest=snapshot.metrics_digest,
        created_at=snapshot.created_at,
    )


def _snapshot_response(snapshot: EditorialPerformanceSnapshot) -> EditorialPerformanceSnapshotResponse:
    canonical = json.dumps(
        snapshot.metrics_json,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    actual_digest = hashlib.sha256(canonical).hexdigest()
    if not hmac.compare_digest(actual_digest, snapshot.metrics_digest):
        raise HTTPException(
            status_code=409,
            detail="Stored performance snapshot integrity check failed",
        )
    metrics = EditorialPerformanceSummary.model_validate(snapshot.metrics_json)
    return EditorialPerformanceSnapshotResponse(
        **_snapshot_list_item(snapshot).model_dump(),
        metrics=metrics,
    )


@router.post("/snapshots", response_model=EditorialPerformanceSnapshotResponse, status_code=201)
def create_performance_snapshot(
    request: Request,
    days: int = Query(default=30, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PERFORMANCE_ROLES)),
) -> EditorialPerformanceSnapshotResponse:
    """Capture an immutable point-in-time copy of the current aggregate report."""
    summary = get_editorial_performance_summary(days, db, user)
    metrics_json = summary.model_dump(mode="json")
    canonical = json.dumps(
        metrics_json,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    snapshot = EditorialPerformanceSnapshot(
        window_days=days,
        window_start=summary.window_start,
        generated_at=summary.generated_at,
        created_by_user_id=user.id,
        metrics_json=metrics_json,
        metrics_digest=digest,
        created_at=utc_now(),
    )
    db.add(snapshot)
    db.flush()
    add_audit_event(
        db,
        action="performance.snapshot_created",
        resource_type="editorial_performance_snapshot",
        resource_id=snapshot.id,
        actor_user_id=user.id,
        outcome="success",
        metadata={
            "window_days": days,
            "metrics_digest": digest,
            "articles_created": summary.editorial.articles_created,
            "articles_published": summary.editorial.articles_published,
            "ai_tasks_total": summary.ai.tasks_total,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(snapshot)
    return _snapshot_response(snapshot)


@router.get("/snapshots", response_model=list[EditorialPerformanceSnapshotListItem])
def list_performance_snapshots(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PERFORMANCE_ROLES)),
) -> list[EditorialPerformanceSnapshotListItem]:
    snapshots = db.scalars(
        select(EditorialPerformanceSnapshot)
        .order_by(desc(EditorialPerformanceSnapshot.created_at), desc(EditorialPerformanceSnapshot.id))
        .limit(limit)
    ).all()
    return [_snapshot_list_item(snapshot) for snapshot in snapshots]


def _numeric_metric_values(value: dict, prefix: str = "") -> dict[str, float]:
    """Flatten stable scalar numeric KPIs; dynamic row arrays are intentionally excluded."""
    output: dict[str, float] = {}
    for key, item in value.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(item, bool):
            continue
        if isinstance(item, dict):
            output.update(_numeric_metric_values(item, path))
        elif isinstance(item, (int, float)):
            output[path] = float(item)
    return output


@router.get("/snapshots/compare", response_model=EditorialPerformanceSnapshotComparisonResponse)
def compare_performance_snapshots(
    baseline_id: str = Query(min_length=36, max_length=36),
    comparison_id: str = Query(min_length=36, max_length=36),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PERFORMANCE_ROLES)),
) -> EditorialPerformanceSnapshotComparisonResponse:
    if baseline_id == comparison_id:
        raise HTTPException(status_code=422, detail="Choose two different performance snapshots")

    baseline = db.get(EditorialPerformanceSnapshot, baseline_id)
    comparison = db.get(EditorialPerformanceSnapshot, comparison_id)
    if baseline is None or comparison is None:
        raise HTTPException(status_code=404, detail="One or both performance snapshots were not found")

    if baseline.window_days != comparison.window_days:
        raise HTTPException(
            status_code=422,
            detail="Performance snapshots must use the same reporting window",
        )

    # Reuse the read-time digest verification; corrupted snapshots never enter a comparison.
    baseline_metrics = _snapshot_response(baseline).metrics.model_dump(mode="json")
    comparison_metrics = _snapshot_response(comparison).metrics.model_dump(mode="json")
    baseline_values = _numeric_metric_values(baseline_metrics)
    comparison_values = _numeric_metric_values(comparison_metrics)

    deltas: list[EditorialPerformanceMetricDelta] = []
    for metric in sorted(set(baseline_values) & set(comparison_values)):
        before = baseline_values[metric]
        after = comparison_values[metric]
        delta = after - before
        percent_change = (delta / abs(before) * 100.0) if before != 0 else None
        deltas.append(
            EditorialPerformanceMetricDelta(
                metric=metric,
                baseline_value=round(before, 6),
                comparison_value=round(after, 6),
                absolute_change=round(delta, 6),
                percent_change=round(percent_change, 2) if percent_change is not None else None,
            )
        )

    return EditorialPerformanceSnapshotComparisonResponse(
        baseline=_snapshot_list_item(baseline),
        comparison=_snapshot_list_item(comparison),
        metrics=deltas,
    )


@router.get("/snapshots/{snapshot_id}/export.csv")
def export_performance_snapshot_csv(
    snapshot_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PERFORMANCE_ROLES)),
) -> Response:
    snapshot = db.get(EditorialPerformanceSnapshot, snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Performance snapshot was not found")

    # Verify the stored immutable snapshot before exporting any of its content.
    metrics = _snapshot_response(snapshot).metrics.model_dump(mode="json")
    numeric_values = _numeric_metric_values(metrics)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["snapshot_id", snapshot.id])
    writer.writerow(["window_days", snapshot.window_days])
    writer.writerow(["generated_at", snapshot.generated_at.isoformat()])
    writer.writerow(["created_at", snapshot.created_at.isoformat()])
    writer.writerow(["metrics_sha256", snapshot.metrics_digest])
    writer.writerow([])
    writer.writerow(["metric", "value"])
    for metric, value in sorted(numeric_values.items()):
        writer.writerow([metric, format(value, ".6f")])

    filename = f"editorial-performance-{snapshot.id}.csv"
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/snapshots/{snapshot_id}", response_model=EditorialPerformanceSnapshotResponse)
def get_performance_snapshot(
    snapshot_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PERFORMANCE_ROLES)),
) -> EditorialPerformanceSnapshotResponse:
    snapshot = db.get(EditorialPerformanceSnapshot, snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Performance snapshot was not found")
    return _snapshot_response(snapshot)
