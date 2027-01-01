from datetime import datetime
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_permissions
from app.models import (
    NewsArticle,
    StaffMessage,
    StaffMessageMention,
    StaffMessageThread,
    StaffMessageThreadMember,
    User,
    UserNotification,
    utc_now,
)
from app.notification_service import add_user_notification
from app.rbac_service import active_permission_slugs
from app.rate_limit import enforce_rate_limit
from app.schemas import (
    StaffDirectoryCandidate,
    StaffMessageCreateRequest,
    StaffMessageListResponse,
    StaffMessageResponse,
    StaffMessageThreadCreateRequest,
    StaffMessageThreadResponse,
)


router = APIRouter(prefix="/api/staff-messages", tags=["staff-messaging"])
STAFF_PERMISSION = "staff_messages.use"
STAFF_ROLES = {
    "reporter", "section_editor", "editor_in_chief", "super_admin",
    "fact_checker", "legal_reviewer", "correspondent", "investigative_journalist",
    "political_reporter", "economic_reporter", "technology_reporter", "sports_reporter",
    "international_reporter", "social_reporter", "science_reporter", "culture_reporter",
    "photojournalist", "video_journalist",
}
PUBLIC_STATES = {
    "published", "correction_draft", "correction_submitted", "correction_approved",
    "correction_revision_required", "correction_rejected",
}


def _membership(db: Session, thread_id: str, user_id: str, *, lock: bool = False) -> StaffMessageThreadMember:
    statement = select(StaffMessageThreadMember).where(
        StaffMessageThreadMember.thread_id == thread_id,
        StaffMessageThreadMember.user_id == user_id,
    )
    if lock:
        statement = statement.with_for_update()
    membership = db.scalar(statement)
    if membership is None:
        # A uniform 404 prevents callers from probing thread IDs.
        raise HTTPException(status_code=404, detail="Conversation not found")
    return membership


def _thread_response(db: Session, thread: StaffMessageThread, membership: StaffMessageThreadMember) -> StaffMessageThreadResponse:
    article = db.get(NewsArticle, thread.article_id) if thread.article_id else None
    last_message = db.scalar(
        select(StaffMessage)
        .where(StaffMessage.thread_id == thread.id)
        .order_by(desc(StaffMessage.created_at), desc(StaffMessage.id))
        .limit(1)
    )
    member_count = int(db.scalar(
        select(func.count(StaffMessageThreadMember.id)).where(
            StaffMessageThreadMember.thread_id == thread.id
        )
    ) or 0)
    unread_query = select(func.count(StaffMessage.id)).where(
        StaffMessage.thread_id == thread.id,
        StaffMessage.sender_user_id != membership.user_id,
    )
    if membership.last_read_at is not None:
        unread_query = unread_query.where(StaffMessage.created_at > membership.last_read_at)
    unread_count = int(db.scalar(unread_query) or 0)
    return StaffMessageThreadResponse(
        id=thread.id,
        thread_type=thread.thread_type,
        title=thread.title,
        article_slug=article.slug if article else None,
        member_count=member_count,
        unread_count=unread_count,
        last_message_preview=last_message.body[:180] if last_message else None,
        last_message_at=last_message.created_at if last_message else None,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


def _message_response(db: Session, item: StaffMessage) -> StaffMessageResponse:
    sender = db.get(User, item.sender_user_id)
    if sender is None:
        raise HTTPException(status_code=409, detail="Message sender is no longer available")
    return StaffMessageResponse(
        id=item.id,
        sender_user_id=sender.id,
        sender_email=sender.email,
        body=item.body,
        created_at=item.created_at,
    )


@router.get("/staff", response_model=list[StaffDirectoryCandidate])
def list_staff_directory(
    request: Request,
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> list[StaffDirectoryCandidate]:
    enforce_rate_limit(request, f"staff-messages:directory:{user.id}", limit=30, window_seconds=60)
    users = db.scalars(
        select(User)
        .where(User.is_active.is_(True), User.role.in_(sorted(STAFF_ROLES)), User.id != user.id)
        .order_by(User.email.asc())
        .limit(limit)
    ).all()
    return [StaffDirectoryCandidate(id=item.id, email=item.email, role=item.role) for item in users]


@router.get("/threads", response_model=list[StaffMessageThreadResponse])
def list_my_threads(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> list[StaffMessageThreadResponse]:
    enforce_rate_limit(request, f"staff-messages:threads:{user.id}", limit=60, window_seconds=60)
    memberships = db.scalars(
        select(StaffMessageThreadMember)
        .where(StaffMessageThreadMember.user_id == user.id)
        .order_by(desc(StaffMessageThreadMember.joined_at))
        .offset(offset)
        .limit(limit)
    ).all()
    result = []
    for membership in memberships:
        thread = db.get(StaffMessageThread, membership.thread_id)
        if thread is not None:
            result.append(_thread_response(db, thread, membership))
    return result


@router.post("/threads", response_model=StaffMessageThreadResponse, status_code=201)
def create_thread(
    payload: StaffMessageThreadCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> StaffMessageThreadResponse:
    enforce_rate_limit(request, f"staff-messages:create:{user.id}", limit=10, window_seconds=60)
    member_ids = list(dict.fromkeys(payload.member_user_ids))
    if user.id not in member_ids:
        member_ids.append(user.id)
    if len(member_ids) < 2:
        raise HTTPException(status_code=422, detail="A conversation requires at least two staff members")
    candidates = db.scalars(
        select(User).where(
            User.id.in_(member_ids),
            User.is_active.is_(True),
            User.role.in_(sorted(STAFF_ROLES)),
        )
    ).all()
    if len(candidates) != len(member_ids):
        raise HTTPException(status_code=422, detail="Every participant must be an active newsroom staff account")

    article = None
    if payload.article_slug:
        article = db.scalar(select(NewsArticle).where(NewsArticle.slug == payload.article_slug))
        if article is None:
            raise HTTPException(status_code=404, detail="News story not found")
        scopes = active_permission_slugs(db, user)
        if article.status not in PUBLIC_STATES and article.author_user_id != user.id and "news.edit_any" not in scopes:
            raise HTTPException(status_code=403, detail="You may not open a conversation about this private story")
    thread_type = "story" if article else "direct"
    default_title = f"گفت‌وگو دربارهٔ {article.title}" if article else "گفت‌وگوی داخلی تحریریه"
    thread = StaffMessageThread(
        thread_type=thread_type,
        title=(payload.title or default_title).strip(),
        article_id=article.id if article else None,
        created_by_user_id=user.id,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(thread)
    db.flush()
    now = utc_now()
    for participant_id in member_ids:
        db.add(StaffMessageThreadMember(
            thread_id=thread.id,
            user_id=participant_id,
            last_read_at=now if participant_id == user.id else None,
            joined_at=now,
        ))
    add_audit_event(
        db,
        action="staff_message.thread_created",
        resource_type="staff_message_thread",
        resource_id=thread.id,
        actor_user_id=user.id,
        metadata={"thread_type": thread_type, "member_count": len(member_ids), "article_id": article.id if article else None},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(thread)
    membership = _membership(db, thread.id, user.id)
    return _thread_response(db, thread, membership)


@router.get(
    "/threads/{thread_id}/members",
    response_model=list[StaffDirectoryCandidate],
)
def list_thread_members(
    thread_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> list[StaffDirectoryCandidate]:
    enforce_rate_limit(
        request,
        f"staff-messages:members:{user.id}",
        limit=60,
        window_seconds=60,
    )
    _membership(db, thread_id, user.id)
    members = db.scalars(
        select(User)
        .join(
            StaffMessageThreadMember,
            StaffMessageThreadMember.user_id == User.id,
        )
        .where(
            StaffMessageThreadMember.thread_id == thread_id,
            User.is_active.is_(True),
            User.role.in_(sorted(STAFF_ROLES)),
            User.id != user.id,
        )
        .order_by(User.email.asc())
        .limit(20)
    ).all()
    return [
        StaffDirectoryCandidate(id=member.id, email=member.email, role=member.role)
        for member in members
    ]


@router.get("/threads/{thread_id}/messages", response_model=StaffMessageListResponse)
def list_thread_messages(
    thread_id: str,
    request: Request,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> StaffMessageListResponse:
    enforce_rate_limit(request, f"staff-messages:read:{user.id}", limit=120, window_seconds=60)
    membership = _membership(db, thread_id, user.id, lock=True)
    thread = db.get(StaffMessageThread, thread_id)
    if thread is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    items = db.scalars(
        select(StaffMessage)
        .where(StaffMessage.thread_id == thread_id)
        .order_by(StaffMessage.created_at.asc(), StaffMessage.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()
    membership.last_read_at = utc_now()
    db.commit()
    return StaffMessageListResponse(
        thread_id=thread_id,
        items=[_message_response(db, item) for item in items],
        limit=limit,
        offset=offset,
    )


@router.post("/threads/{thread_id}/messages", response_model=StaffMessageResponse, status_code=201)
def send_thread_message(
    thread_id: str,
    payload: StaffMessageCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> StaffMessageResponse:
    enforce_rate_limit(request, f"staff-messages:send:{user.id}", limit=60, window_seconds=60)
    membership = _membership(db, thread_id, user.id, lock=True)
    thread = db.get(StaffMessageThread, thread_id)
    if thread is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Message body cannot be blank")
    now = utc_now()
    item = StaffMessage(
        thread_id=thread.id,
        sender_user_id=user.id,
        body=body,
        created_at=now,
    )
    db.add(item)
    thread.updated_at = now
    db.flush()
    member_rows = db.scalars(
        select(StaffMessageThreadMember).where(StaffMessageThreadMember.thread_id == thread.id)
    ).all()
    member_user_ids = [member.user_id for member in member_rows]
    member_users = db.scalars(
        select(User).where(
            User.id.in_(member_user_ids),
            User.is_active.is_(True),
        )
    ).all() if member_user_ids else []
    email_to_user_id = {
        member_user.email.strip().casefold(): member_user.id
        for member_user in member_users
    }

    requested_mentions = {
        address.strip().casefold()
        for address in re.findall(
            r"(?<![\\w@])@([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,})",
            body,
        )
    }
    unknown_mentions = requested_mentions.difference(email_to_user_id)
    if unknown_mentions:
        raise HTTPException(
            status_code=422,
            detail="Every @mention must reference an active member of this conversation.",
        )

    mentioned_user_ids = {
        email_to_user_id[address]
        for address in requested_mentions
        if email_to_user_id[address] != user.id
    }
    for mentioned_user_id in sorted(mentioned_user_ids):
        db.add(
            StaffMessageMention(
                message_id=item.id,
                thread_id=thread.id,
                mentioned_user_id=mentioned_user_id,
                created_at=now,
            )
        )

    conversation_url = "/newsroom/messages?thread=" + quote(thread.id, safe="")
    for member in member_rows:
        if member.user_id == user.id or member.muted:
            continue
        is_mentioned = member.user_id in mentioned_user_ids
        add_user_notification(
            db,
            recipient_user_id=member.user_id,
            actor_user_id=user.id,
            notification_type=(
                "staff_message_mention" if is_mentioned else "staff_message_received"
            ),
            title=(
                "در پیام تحریریه به شما اشاره شد"
                if is_mentioned
                else "پیام جدید در گفت‌وگوی تحریریه"
            ),
            message=(
                "شما در گفت‌وگوی «" + thread.title + "» نام برده شده‌اید."
                if is_mentioned
                else body[:240]
            ),
            resource_type="staff_message_thread",
            resource_id=thread.id,
            action_url=conversation_url,
        )
    add_audit_event(
        db,
        action="staff_message.sent",
        resource_type="staff_message_thread",
        resource_id=thread.id,
        actor_user_id=user.id,
        metadata={
            "message_id": item.id,
            "body_length": len(body),
            "mention_count": len(mentioned_user_ids),
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(item)
    return _message_response(db, item)


@router.post("/threads/{thread_id}/read")
def mark_thread_read(
    thread_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(STAFF_PERMISSION)),
) -> dict[str, bool]:
    enforce_rate_limit(request, f"staff-messages:mark-read:{user.id}", limit=120, window_seconds=60)
    membership = _membership(db, thread_id, user.id, lock=True)
    membership.last_read_at = utc_now()
    db.commit()
    return {"success": True}
