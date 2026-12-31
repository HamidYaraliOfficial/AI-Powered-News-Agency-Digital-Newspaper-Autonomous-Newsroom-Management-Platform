from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import get_current_user, require_permissions
from app.models import NewsArticle, NewsAssignment, NewsAssignmentEvent, User, utc_now
from app.notification_service import add_user_notification
from app.rbac_service import active_permission_slugs, active_role_slugs
from app.schemas import (
    NewsAssignmentCreate,
    NewsAssignmentArticleOption,
    NewsAssignmentEventResponse,
    NewsAssignmentResponse,
    NewsAssignmentStaffCandidate,
    NewsAssignmentStatusUpdate,
)


router = APIRouter(prefix="/api", tags=["editorial-assignments"])

ASSIGNMENT_PERMISSION = {
    "reporting": "news.create",
    "editing": "news.review",
    "copy_edit": "news.edit_own",
    "fact_check": "news.fact_check",
    "legal_review": "news.legal_review",
    "publication": "news.publish",
}

ACTIVE_ASSIGNMENT_STATES = ("assigned", "accepted", "in_progress", "blocked")
ASSIGNEE_TRANSITIONS = {
    "assigned": {"accepted", "in_progress"},
    "accepted": {"in_progress", "blocked", "completed"},
    "in_progress": {"blocked", "completed"},
    "blocked": {"in_progress"},
}


def _assignment_response(db: Session, assignment: NewsAssignment) -> NewsAssignmentResponse:
    article = db.get(NewsArticle, assignment.article_id)
    assignee = db.get(User, assignment.assigned_to_user_id)
    assigner = db.get(User, assignment.assigned_by_user_id)
    if article is None or assignee is None or assigner is None:
        raise HTTPException(status_code=404, detail="Assignment resource not found")
    return NewsAssignmentResponse(
        id=assignment.id,
        article_id=article.id,
        article_slug=article.slug,
        article_title=article.title,
        assigned_to_user_id=assignee.id,
        assigned_to_email=assignee.email,
        assigned_by_user_id=assigner.id,
        assigned_by_email=assigner.email,
        assignment_type=assignment.assignment_type,
        status=assignment.status,
        priority=assignment.priority,
        due_at=assignment.due_at,
        note=assignment.note,
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
        completed_at=assignment.completed_at,
    )


def _record_assignment_event(
    db: Session,
    *,
    assignment: NewsAssignment,
    actor: User,
    event_type: str,
    from_status: str | None,
    to_status: str | None,
    note: str | None,
) -> None:
    db.add(
        NewsAssignmentEvent(
            assignment_id=assignment.id,
            actor_user_id=actor.id,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            note=note,
            details_json={"assignment_type": assignment.assignment_type, "priority": assignment.priority},
        )
    )


@router.get("/assignments/capabilities")
def assignment_capabilities(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, bool]:
    return {"can_assign": "news.assign" in active_permission_slugs(db, user)}


@router.get("/assignments/mine", response_model=list[NewsAssignmentResponse])
def list_my_assignments(
    assignment_status: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[NewsAssignmentResponse]:
    if assignment_status is not None and assignment_status not in {
        "assigned", "accepted", "in_progress", "blocked", "completed", "cancelled"
    }:
        raise HTTPException(status_code=422, detail="Invalid assignment status")
    statement = (
        select(NewsAssignment)
        .where(NewsAssignment.assigned_to_user_id == user.id)
        .order_by(
            NewsAssignment.due_at.is_(None),
            NewsAssignment.due_at,
            desc(NewsAssignment.created_at),
        )
        .limit(200)
    )
    if assignment_status:
        statement = statement.where(NewsAssignment.status == assignment_status)
    assignments = db.scalars(statement).all()
    return [_assignment_response(db, item) for item in assignments]


@router.get("/assignments/articles", response_model=list[NewsAssignmentArticleOption])
def search_assignable_articles(
    query: str = Query(min_length=2, max_length=160),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("news.assign")),
) -> list[NewsAssignmentArticleOption]:
    pattern = "%" + query.strip() + "%"
    articles = db.scalars(
        select(NewsArticle)
        .where(
            NewsArticle.status.not_in(("unpublished", "retracted")),
            (NewsArticle.title.ilike(pattern) | NewsArticle.slug.ilike(pattern)),
        )
        .order_by(desc(NewsArticle.updated_at))
        .limit(30)
    ).all()
    return [
        NewsAssignmentArticleOption(
            id=article.id,
            slug=article.slug,
            title=article.title,
            status=article.status,
            current_version_number=article.current_version_number,
            published_version_number=article.published_version_number,
        )
        for article in articles
    ]


@router.get("/assignments/staff", response_model=list[NewsAssignmentStaffCandidate])
def search_assignable_staff(
    assignment_type: str = Query(min_length=1),
    query: str = Query(min_length=2, max_length=160),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("news.assign")),
) -> list[NewsAssignmentStaffCandidate]:
    required_permission = ASSIGNMENT_PERMISSION.get(assignment_type)
    if required_permission is None:
        raise HTTPException(status_code=422, detail="Unknown assignment type")
    users = db.scalars(
        select(User)
        .where(User.is_active.is_(True), func.lower(User.email).contains(query.lower()))
        .order_by(User.email)
        .limit(30)
    ).all()
    candidates = []
    for candidate in users:
        permissions = active_permission_slugs(db, candidate)
        if required_permission in permissions:
            candidates.append(
                NewsAssignmentStaffCandidate(
                    id=candidate.id,
                    email=candidate.email,
                    roles=sorted(active_role_slugs(db, candidate)),
                )
            )
    return candidates


@router.post(
    "/news/{article_id}/assignments",
    response_model=NewsAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_article_assignment(
    article_id: str,
    payload: NewsAssignmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_permissions("news.assign")),
) -> NewsAssignmentResponse:
    article = db.get(NewsArticle, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="News article not found")
    if article.status in {"unpublished", "retracted"}:
        raise HTTPException(status_code=409, detail="Cannot assign work to a withdrawn or retracted story")
    assignee = db.get(User, payload.assigned_to_user_id)
    if assignee is None or not assignee.is_active:
        raise HTTPException(status_code=404, detail="Active assignee not found")

    if payload.assignment_type in {"fact_check", "legal_review"} and assignee.id == article.author_user_id:
        raise HTTPException(status_code=409, detail="The article author cannot be assigned an independent review")
    required_permission = ASSIGNMENT_PERMISSION[payload.assignment_type]
    if required_permission not in active_permission_slugs(db, assignee):
        raise HTTPException(
            status_code=422,
            detail="The selected staff member does not have the permission required for this assignment type",
        )

    due_at = payload.due_at
    if due_at is not None:
        if due_at.tzinfo is None or due_at.utcoffset() is None:
            raise HTTPException(status_code=422, detail="due_at must include a timezone offset")
        due_at = due_at.astimezone(timezone.utc)
        if due_at <= utc_now():
            raise HTTPException(status_code=422, detail="due_at must be in the future")

    duplicate = db.scalar(
        select(NewsAssignment.id).where(
            NewsAssignment.article_id == article.id,
            NewsAssignment.assigned_to_user_id == assignee.id,
            NewsAssignment.assignment_type == payload.assignment_type,
            NewsAssignment.status.in_(ACTIVE_ASSIGNMENT_STATES),
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="An active assignment of this type already exists for this staff member")

    assignment = NewsAssignment(
        article_id=article.id,
        assigned_to_user_id=assignee.id,
        assigned_by_user_id=actor.id,
        assignment_type=payload.assignment_type,
        status="assigned",
        priority=payload.priority,
        due_at=due_at,
        note=payload.note,
    )
    db.add(assignment)
    db.flush()
    _record_assignment_event(
        db,
        assignment=assignment,
        actor=actor,
        event_type="created",
        from_status=None,
        to_status="assigned",
        note=payload.note,
    )
    add_user_notification(
        db,
        recipient_user_id=assignee.id,
        actor_user_id=actor.id,
        notification_type="assignment_created",
        title="وظیفهٔ جدید برای شما",
        message="یک وظیفهٔ جدید برای خبر «" + article.title + "» به شما تخصیص داده شد.",
        resource_type="news_assignment",
        resource_id=assignment.id,
        action_url="/newsroom/assignments",
    )
    add_audit_event(
        db,
        action="news.assignment_created",
        resource_type="news_assignment",
        resource_id=assignment.id,
        actor_user_id=actor.id,
        metadata={
            "article_id": article.id,
            "assignee_user_id": assignee.id,
            "assignment_type": assignment.assignment_type,
            "priority": assignment.priority,
            "due_at": due_at.isoformat() if due_at else None,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(assignment)
    return _assignment_response(db, assignment)


@router.get(
    "/news/{article_id}/assignments",
    response_model=list[NewsAssignmentResponse],
)
def list_article_assignments(
    article_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("news.assign")),
) -> list[NewsAssignmentResponse]:
    if db.get(NewsArticle, article_id) is None:
        raise HTTPException(status_code=404, detail="News article not found")
    assignments = db.scalars(
        select(NewsAssignment)
        .where(NewsAssignment.article_id == article_id)
        .order_by(desc(NewsAssignment.created_at))
        .limit(100)
    ).all()
    return [_assignment_response(db, item) for item in assignments]


@router.patch(
    "/assignments/{assignment_id}",
    response_model=NewsAssignmentResponse,
)
def update_assignment_status(
    assignment_id: str,
    payload: NewsAssignmentStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> NewsAssignmentResponse:
    assignment = db.get(NewsAssignment, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Assignment not found")

    is_assignee = assignment.assigned_to_user_id == actor.id
    can_manage = "news.assign" in active_permission_slugs(db, actor)
    if not is_assignee and not can_manage:
        raise HTTPException(status_code=403, detail="Only the assignee or an assignment manager can update this task")
    if assignment.status in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail="A completed or cancelled assignment is terminal")
    if payload.status == "cancelled":
        if not can_manage:
            raise HTTPException(status_code=403, detail="Only an assignment manager can cancel a task")
    elif not is_assignee and can_manage:
        raise HTTPException(status_code=422, detail="Managers can cancel tasks; assignees own progress transitions")
    elif payload.status not in ASSIGNEE_TRANSITIONS.get(assignment.status, set()):
        raise HTTPException(status_code=409, detail="Invalid assignment status transition")

    previous_status = assignment.status
    assignment.status = payload.status
    assignment.updated_at = utc_now()
    if payload.status == "completed":
        assignment.completed_at = utc_now()
    _record_assignment_event(
        db,
        assignment=assignment,
        actor=actor,
        event_type="status_changed",
        from_status=previous_status,
        to_status=payload.status,
        note=payload.note,
    )
    recipient_id = (
        assignment.assigned_to_user_id
        if payload.status == "cancelled"
        else assignment.assigned_by_user_id
    )
    article = db.get(NewsArticle, assignment.article_id)
    title = "وظیفه لغو شد" if payload.status == "cancelled" else "وضعیت وظیفه تغییر کرد"
    message = (
        "وظیفهٔ خبر «" + (article.title if article else assignment.article_id) + "» لغو شد."
        if payload.status == "cancelled"
        else "وضعیت وظیفهٔ خبر «" + (article.title if article else assignment.article_id) + "» به «" + payload.status + "» تغییر کرد."
    )
    add_user_notification(
        db,
        recipient_user_id=recipient_id,
        actor_user_id=actor.id,
        notification_type="assignment_cancelled" if payload.status == "cancelled" else "assignment_status_changed",
        title=title,
        message=message,
        resource_type="news_assignment",
        resource_id=assignment.id,
        action_url="/newsroom/assignments",
    )
    add_audit_event(
        db,
        action="news.assignment_status_changed",
        resource_type="news_assignment",
        resource_id=assignment.id,
        actor_user_id=actor.id,
        metadata={"from_status": previous_status, "to_status": payload.status},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(assignment)
    return _assignment_response(db, assignment)


@router.get(
    "/assignments/{assignment_id}/events",
    response_model=list[NewsAssignmentEventResponse],
)
def list_assignment_events(
    assignment_id: str,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> list[NewsAssignmentEventResponse]:
    assignment = db.get(NewsAssignment, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    can_manage = "news.assign" in active_permission_slugs(db, actor)
    if assignment.assigned_to_user_id != actor.id and not can_manage:
        raise HTTPException(status_code=403, detail="Assignment event history is private")
    events = db.scalars(
        select(NewsAssignmentEvent)
        .where(NewsAssignmentEvent.assignment_id == assignment.id)
        .order_by(NewsAssignmentEvent.created_at, NewsAssignmentEvent.id)
    ).all()
    return [
        NewsAssignmentEventResponse(
            id=event.id,
            assignment_id=event.assignment_id,
            actor_user_id=event.actor_user_id,
            event_type=event.event_type,
            from_status=event.from_status,
            to_status=event.to_status,
            note=event.note,
            details_json=event.details_json,
            created_at=event.created_at,
        )
        for event in events
    ]
