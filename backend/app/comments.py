from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import get_current_user, require_permissions
from app.models import (
    NewsArticle,
    NewsComment,
    NewsCommentAppeal,
    NewsCommentEvent,
    NewsCommentReport,
    NewsCommentUserBlock,
    NewsVersion,
    ReporterProfile,
    User,
    utc_now,
)
from app.rate_limit import enforce_rate_limit
from app.schemas import (
    NewsCommentAdminListResponse,
    NewsCommentAdminResponse,
    NewsCommentAppealCreateRequest,
    NewsCommentAppealModerationRequest,
    NewsCommentAppealResponse,
    NewsCommentCreateRequest,
    NewsCommentEditRequest,
    NewsCommentMineListResponse,
    NewsCommentMineResponse,
    NewsCommentModerationRequest,
    NewsCommentPublicListResponse,
    NewsCommentPublicResponse,
    NewsCommentReportAdminResponse,
    NewsCommentReportListResponse,
    NewsCommentReportRequest,
    NewsCommentUserBlockCreateRequest,
    NewsCommentUserBlockLiftRequest,
    NewsCommentUserBlockListResponse,
    NewsCommentUserBlockResponse,
)
from app.news import PUBLIC_ARTICLE_STATES
from app.notification_service import add_user_notification


router = APIRouter(prefix="/api", tags=["news comments"])
CREATE_PERMISSION = "comments.create"
REPORT_PERMISSION = "comments.report"
APPEAL_PERMISSION = "comments.appeal"
MODERATE_PERMISSION = "comments.moderate"
REPORT_THRESHOLD = 3


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _active_user_comment_block(db: Session, user_id: str) -> NewsCommentUserBlock | None:
    now = utc_now()
    blocks = db.scalars(
        select(NewsCommentUserBlock)
        .where(
            NewsCommentUserBlock.user_id == user_id,
            NewsCommentUserBlock.lifted_at.is_(None),
        )
        .order_by(desc(NewsCommentUserBlock.created_at))
        .limit(20)
    ).all()
    for block in blocks:
        expires_at = _normalize_utc(block.expires_at)
        if expires_at is None or expires_at > now:
            return block
    return None


def _user_block_response(db: Session, block: NewsCommentUserBlock) -> NewsCommentUserBlockResponse:
    blocked_user = db.get(User, block.user_id)
    return NewsCommentUserBlockResponse(
        id=block.id,
        user_id=block.user_id,
        user_email=blocked_user.email if blocked_user and blocked_user.is_active else None,
        blocked_by_user_id=block.blocked_by_user_id,
        reason=block.reason,
        expires_at=block.expires_at,
        lifted_at=block.lifted_at,
        lifted_by_user_id=block.lifted_by_user_id,
        lift_reason=block.lift_reason,
        created_at=block.created_at,
    )


def _public_article(db: Session, slug: str) -> NewsArticle:
    article = db.scalar(
        select(NewsArticle).where(
            NewsArticle.slug == slug,
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
    )
    if article is None:
        raise HTTPException(status_code=404, detail="Published article not found")
    return article


def _comment_author_label(db: Session, author_user_id: str | None) -> str:
    if author_user_id is None:
        return "خواننده"
    user = db.get(User, author_user_id)
    if user is None or not user.is_active:
        return "خواننده"
    profile = db.scalar(
        select(ReporterProfile).where(
            ReporterProfile.user_id == user.id,
            ReporterProfile.is_public.is_(True),
        )
    )
    return profile.display_name if profile is not None else "خواننده"


def _public_response(db: Session, comment: NewsComment) -> NewsCommentPublicResponse:
    return NewsCommentPublicResponse(
        id=comment.id,
        parent_id=comment.parent_id,
        content=comment.content,
        author_label=_comment_author_label(db, comment.author_user_id),
        created_at=comment.created_at,
        updated_at=comment.updated_at,
        edited_at=comment.edited_at,
    )


def _article_for_comment(db: Session, comment: NewsComment) -> NewsArticle:
    article = db.get(NewsArticle, comment.article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Comment article not found")
    return article


def _mine_response(db: Session, comment: NewsComment) -> NewsCommentMineResponse:
    article = _article_for_comment(db, comment)
    public_version = None
    if article.published_version_number is not None:
        public_version = db.scalar(
            select(NewsVersion).where(
                NewsVersion.article_id == article.id,
                NewsVersion.version_number == article.published_version_number,
            )
        )
    return NewsCommentMineResponse(
        id=comment.id,
        article_slug=article.slug,
        article_title=public_version.title if public_version else article.title,
        parent_id=comment.parent_id,
        content=comment.content,
        status=comment.status,
        report_count=comment.report_count,
        moderation_reason=comment.moderation_reason,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
        edited_at=comment.edited_at,
    )


def _admin_response(db: Session, comment: NewsComment) -> NewsCommentAdminResponse:
    article = _article_for_comment(db, comment)
    author = db.get(User, comment.author_user_id) if comment.author_user_id else None
    return NewsCommentAdminResponse(
        id=comment.id,
        article_slug=article.slug,
        article_title=article.title,
        author_user_id=comment.author_user_id,
        author_email=author.email if author and author.is_active else None,
        parent_id=comment.parent_id,
        content=comment.content,
        status=comment.status,
        report_count=comment.report_count,
        moderation_reason=comment.moderation_reason,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
        moderated_at=comment.moderated_at,
    )


def _appeal_response(db: Session, appeal: NewsCommentAppeal) -> NewsCommentAppealResponse:
    comment = db.get(NewsComment, appeal.comment_id)
    article = _article_for_comment(db, comment) if comment else None
    appellant = db.get(User, appeal.appellant_user_id)
    return NewsCommentAppealResponse(
        id=appeal.id,
        comment_id=appeal.comment_id,
        article_slug=article.slug if article else "",
        article_title=article.title if article else "",
        appellant_email=appellant.email if appellant and appellant.is_active else None,
        reason=appeal.reason,
        status=appeal.status,
        reviewer_note=appeal.reviewer_note,
        created_at=appeal.created_at,
        reviewed_at=appeal.reviewed_at,
    )


def _report_response(db: Session, report: NewsCommentReport) -> NewsCommentReportAdminResponse:
    comment = db.get(NewsComment, report.comment_id)
    article = _article_for_comment(db, comment) if comment else None
    reporter = db.get(User, report.reporter_user_id)
    return NewsCommentReportAdminResponse(
        id=report.id,
        comment_id=report.comment_id,
        article_slug=article.slug if article else "",
        article_title=article.title if article else "",
        reporter_email=reporter.email if reporter and reporter.is_active else None,
        reason=report.reason,
        details=report.details,
        status=report.status,
        created_at=report.created_at,
    )


def _comment_event(
    db: Session,
    *,
    comment: NewsComment,
    actor: User | None,
    event_type: str,
    from_status: str | None,
    to_status: str | None,
    reason: str | None = None,
) -> None:
    db.add(
        NewsCommentEvent(
            comment_id=comment.id,
            actor_user_id=actor.id if actor else None,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            reason=reason,
            created_at=utc_now(),
        )
    )


def _audit(
    db: Session,
    *,
    request: Request,
    actor: User,
    action: str,
    comment: NewsComment,
    metadata: dict | None = None,
) -> None:
    add_audit_event(
        db,
        action=action,
        resource_type="news_comment",
        resource_id=comment.id,
        actor_user_id=actor.id,
        metadata=metadata or {},
        request_id=getattr(request.state, "request_id", None),
    )


def _notify_user(
    db: Session,
    *,
    recipient_user_id: str,
    actor: User,
    title: str,
    message: str,
    resource_type: str,
    resource_id: str,
) -> None:
    recipient = db.get(User, recipient_user_id)
    if recipient is None or not recipient.is_active or recipient.id == actor.id:
        return
    add_user_notification(
        db,
        recipient_user_id=recipient.id,
        actor_user_id=actor.id,
        notification_type="comment_moderation_update",
        title=title,
        message=message,
        resource_type=resource_type,
        resource_id=resource_id,
        action_url="/account/comments",
    )


def _notify_comment_author(
    db: Session,
    *,
    comment: NewsComment,
    actor: User,
    title: str,
    message: str,
) -> None:
    if comment.author_user_id is None:
        return
    _notify_user(
        db,
        recipient_user_id=comment.author_user_id,
        actor=actor,
        title=title,
        message=message,
        resource_type="news_comment",
        resource_id=comment.id,
    )


@router.get(
    "/news/{slug}/comments",
    response_model=NewsCommentPublicListResponse,
)
def list_public_comments(
    slug: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> NewsCommentPublicListResponse:
    article = _public_article(db, slug)
    approved_parent_ids = select(NewsComment.id).where(
        NewsComment.article_id == article.id,
        NewsComment.status == "approved",
        NewsComment.parent_id.is_(None),
    )
    visible = (
        NewsComment.article_id == article.id,
        NewsComment.status == "approved",
        or_(NewsComment.parent_id.is_(None), NewsComment.parent_id.in_(approved_parent_ids)),
    )
    total = int(db.scalar(select(func.count(NewsComment.id)).where(*visible)) or 0)
    comments = db.scalars(
        select(NewsComment)
        .where(*visible)
        .order_by(NewsComment.created_at.asc(), NewsComment.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return NewsCommentPublicListResponse(
        items=[_public_response(db, comment) for comment in comments],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/news/{slug}/comments",
    response_model=NewsCommentMineResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    slug: str,
    payload: NewsCommentCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(CREATE_PERMISSION)),
) -> NewsCommentMineResponse:
    enforce_rate_limit(
        request,
        "comments:create:" + user.id,
        limit=5 if user.is_active else 1,
        window_seconds=900,
    )
    article = _public_article(db, slug)
    active_block = _active_user_comment_block(db, user.id)
    if active_block is not None:
        raise HTTPException(
            status_code=403,
            detail="Comment posting is suspended: " + active_block.reason,
        )
    content = payload.content.strip()
    if len(content) < 3:
        raise HTTPException(status_code=422, detail="Comment must contain at least three characters")

    if payload.parent_id:
        parent = db.scalar(
            select(NewsComment)
            .where(NewsComment.id == payload.parent_id)
            .with_for_update()
        )
        if (
            parent is None
            or parent.article_id != article.id
            or parent.parent_id is not None
            or parent.status != "approved"
        ):
            raise HTTPException(status_code=404, detail="Reply target is unavailable")

    comment = NewsComment(
        article_id=article.id,
        author_user_id=user.id,
        parent_id=payload.parent_id,
        content=content,
        status="pending",
        report_count=0,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(comment)
    db.flush()
    _comment_event(
        db,
        comment=comment,
        actor=user,
        event_type="created",
        from_status=None,
        to_status="pending",
    )
    _audit(
        db,
        request=request,
        actor=user,
        action="comments.created",
        comment=comment,
        metadata={"article_id": article.id, "has_parent": bool(payload.parent_id)},
    )
    db.commit()
    db.refresh(comment)
    return _mine_response(db, comment)


@router.get("/comments/mine", response_model=NewsCommentMineListResponse)
def list_my_comments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(CREATE_PERMISSION)),
) -> NewsCommentMineListResponse:
    statement = select(NewsComment).where(NewsComment.author_user_id == user.id)
    total = int(db.scalar(select(func.count(NewsComment.id)).where(NewsComment.author_user_id == user.id)) or 0)
    comments = db.scalars(
        statement.order_by(desc(NewsComment.created_at), desc(NewsComment.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return NewsCommentMineListResponse(
        items=[_mine_response(db, comment) for comment in comments],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/comments/{comment_id}", response_model=NewsCommentMineResponse)
def edit_own_comment(
    comment_id: str,
    payload: NewsCommentEditRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(CREATE_PERMISSION)),
) -> NewsCommentMineResponse:
    enforce_rate_limit(
        request,
        "comments:edit:" + user.id,
        limit=10,
        window_seconds=900,
    )
    comment = db.scalar(
        select(NewsComment)
        .where(NewsComment.id == comment_id)
        .with_for_update()
    )
    if comment is None or comment.author_user_id != user.id:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.status not in {"pending", "approved"}:
        raise HTTPException(status_code=409, detail="This comment is not editable")
    content = payload.content.strip()
    if len(content) < 3:
        raise HTTPException(status_code=422, detail="Comment must contain at least three characters")

    previous_status = comment.status
    comment.content = content
    comment.edited_at = utc_now()
    comment.updated_at = utc_now()
    if previous_status == "approved":
        comment.status = "pending"
        comment.moderation_reason = None
        comment.moderated_by_user_id = None
        comment.moderated_at = None
    _comment_event(
        db,
        comment=comment,
        actor=user,
        event_type="edited",
        from_status=previous_status,
        to_status=comment.status,
        reason="Edited comments return to the moderation queue.",
    )
    _audit(
        db,
        request=request,
        actor=user,
        action="comments.edited",
        comment=comment,
        metadata={"returned_to_review": previous_status == "approved"},
    )
    db.commit()
    db.refresh(comment)
    return _mine_response(db, comment)


@router.post(
    "/comments/{comment_id}/reports",
    status_code=status.HTTP_201_CREATED,
)
def report_comment(
    comment_id: str,
    payload: NewsCommentReportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(REPORT_PERMISSION)),
) -> dict:
    enforce_rate_limit(
        request,
        "comments:report:" + user.id,
        limit=10 if user.is_active else 1,
        window_seconds=3600,
    )
    comment = db.scalar(
        select(NewsComment)
        .where(NewsComment.id == comment_id)
        .with_for_update()
    )
    if comment is None or comment.author_user_id == user.id:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.status not in {"pending", "approved"}:
        raise HTTPException(status_code=409, detail="This comment is not accepting reports")

    duplicate = db.scalar(
        select(NewsCommentReport.id).where(
            NewsCommentReport.comment_id == comment.id,
            NewsCommentReport.reporter_user_id == user.id,
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="You have already reported this comment")

    report = NewsCommentReport(
        comment_id=comment.id,
        reporter_user_id=user.id,
        reason=payload.reason,
        details=payload.details.strip() if payload.details else None,
        status="open",
        created_at=utc_now(),
    )
    db.add(report)
    db.flush()
    previous_status = comment.status
    open_reports = int(
        db.scalar(
            select(func.count(NewsCommentReport.id)).where(
                NewsCommentReport.comment_id == comment.id,
                NewsCommentReport.status == "open",
            )
        ) or 0
    )
    comment.report_count = open_reports
    if open_reports >= REPORT_THRESHOLD:
        comment.status = "reported"
        comment.moderation_reason = "Temporarily hidden after reaching the unique-user report threshold; moderator review required."
        comment.moderated_at = utc_now()
        comment.moderated_by_user_id = None
        _comment_event(
            db,
            comment=comment,
            actor=user,
            event_type="report_threshold_reached",
            from_status=previous_status,
            to_status="reported",
        )
        _notify_comment_author(
            db,
            comment=comment,
            actor=user,
            title="دیدگاه برای بررسی موقتاً پنهان شد",
            message=(
                "پس از دریافت چند گزارش از کاربران مستقل، دیدگاه شما تا بررسی ناظر از نمایش عمومی خارج شد. "
                "این وضعیت تصمیم نهایی دربارهٔ دیدگاه نیست. برای پیگیری به صفحهٔ دیدگاه‌های من مراجعه کنید."
            ),
        )
    _audit(
        db,
        request=request,
        actor=user,
        action="comments.reported",
        comment=comment,
        metadata={"reason": payload.reason, "open_report_count": open_reports},
    )
    db.commit()
    return {"message": "Report received for moderator review.", "status": comment.status}


@router.post(
    "/comments/{comment_id}/appeals",
    response_model=NewsCommentAppealResponse,
    status_code=status.HTTP_201_CREATED,
)
def appeal_comment_moderation(
    comment_id: str,
    payload: NewsCommentAppealCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(APPEAL_PERMISSION)),
) -> NewsCommentAppealResponse:
    enforce_rate_limit(
        request,
        "comments:appeal:" + user.id,
        limit=5,
        window_seconds=3600,
    )
    comment = db.scalar(
        select(NewsComment)
        .where(NewsComment.id == comment_id)
        .with_for_update()
    )
    if comment is None or comment.author_user_id != user.id:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.status not in {"rejected", "hidden", "reported", "spam"}:
        raise HTTPException(status_code=409, detail="This comment does not have an appealable moderation state")
    existing = db.scalar(
        select(NewsCommentAppeal.id).where(
            NewsCommentAppeal.comment_id == comment.id,
            NewsCommentAppeal.appellant_user_id == user.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="An appeal has already been submitted for this comment")

    appeal = NewsCommentAppeal(
        comment_id=comment.id,
        appellant_user_id=user.id,
        reason=payload.reason.strip(),
        status="pending",
        created_at=utc_now(),
    )
    db.add(appeal)
    _comment_event(
        db,
        comment=comment,
        actor=user,
        event_type="appeal_submitted",
        from_status=comment.status,
        to_status=comment.status,
    )
    _audit(
        db,
        request=request,
        actor=user,
        action="comments.appeal_submitted",
        comment=comment,
        metadata={"appeal_id": appeal.id},
    )
    db.commit()
    db.refresh(appeal)
    return _appeal_response(db, appeal)


@router.get(
    "/comments/manage/users/{user_id}/blocks",
    response_model=NewsCommentUserBlockListResponse,
)
def list_user_comment_blocks(
    user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentUserBlockListResponse:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    blocks = db.scalars(
        select(NewsCommentUserBlock)
        .where(NewsCommentUserBlock.user_id == user_id)
        .order_by(desc(NewsCommentUserBlock.created_at))
        .limit(50)
    ).all()
    return NewsCommentUserBlockListResponse(
        items=[_user_block_response(db, block) for block in blocks]
    )


@router.post(
    "/comments/manage/users/{user_id}/blocks",
    response_model=NewsCommentUserBlockResponse,
    status_code=status.HTTP_201_CREATED,
)
def block_user_from_commenting(
    user_id: str,
    payload: NewsCommentUserBlockCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentUserBlockResponse:
    enforce_rate_limit(
        request,
        "comments:block:" + user.id,
        limit=30,
        window_seconds=3600,
    )
    target = db.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == user.id:
        raise HTTPException(status_code=422, detail="A moderator cannot suspend their own comment access")
    if not target.is_active:
        raise HTTPException(status_code=409, detail="Inactive accounts cannot submit comments")

    now = utc_now()
    expires_at = payload.expires_at
    if expires_at is not None:
        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            raise HTTPException(status_code=422, detail="Block expiry must include a timezone")
        expires_at = _normalize_utc(expires_at)
        if expires_at <= now:
            raise HTTPException(status_code=422, detail="Block expiry must be in the future")

    existing = _active_user_comment_block(db, target.id)
    if existing is not None:
        raise HTTPException(status_code=409, detail="User already has an active comment suspension")

    block = NewsCommentUserBlock(
        user_id=target.id,
        blocked_by_user_id=user.id,
        reason=payload.reason.strip(),
        expires_at=expires_at,
        created_at=now,
    )
    db.add(block)
    db.flush()
    add_audit_event(
        db,
        action="comments.user_blocked",
        resource_type="user",
        resource_id=target.id,
        actor_user_id=user.id,
        metadata={
            "block_id": block.id,
            "expires_at": expires_at.isoformat() if expires_at else None,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    expiry_note = "بدون تاریخ پایان" if expires_at is None else "تا " + expires_at.isoformat()
    _notify_user(
        db,
        recipient_user_id=target.id,
        actor=user,
        title="محدودیت ثبت دیدگاه در حساب شما فعال شد",
        message="ثبت دیدگاه در حساب شما تعلیق شد (" + expiry_note + "). دلیل ثبت‌شده: " + block.reason,
        resource_type="news_comment_block",
        resource_id=block.id,
    )
    db.commit()
    db.refresh(block)
    return _user_block_response(db, block)


@router.post(
    "/comments/manage/blocks/{block_id}/lift",
    response_model=NewsCommentUserBlockResponse,
)
def lift_comment_user_block(
    block_id: str,
    payload: NewsCommentUserBlockLiftRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentUserBlockResponse:
    block = db.scalar(
        select(NewsCommentUserBlock)
        .where(NewsCommentUserBlock.id == block_id)
        .with_for_update()
    )
    if block is None:
        raise HTTPException(status_code=404, detail="Comment suspension not found")
    if block.lifted_at is not None:
        raise HTTPException(status_code=409, detail="Comment suspension has already been lifted")
    block.lifted_at = utc_now()
    block.lifted_by_user_id = user.id
    block.lift_reason = payload.reason.strip()
    add_audit_event(
        db,
        action="comments.user_block_lifted",
        resource_type="user",
        resource_id=block.user_id,
        actor_user_id=user.id,
        metadata={"block_id": block.id},
        request_id=getattr(request.state, "request_id", None),
    )
    _notify_user(
        db,
        recipient_user_id=block.user_id,
        actor=user,
        title="محدودیت ثبت دیدگاه رفع شد",
        message="محدودیت ثبت دیدگاه از حساب شما برداشته شد. دلیل ثبت‌شده: " + block.lift_reason,
        resource_type="news_comment_block",
        resource_id=block.id,
    )
    db.commit()
    db.refresh(block)
    return _user_block_response(db, block)


@router.get("/comments/manage", response_model=NewsCommentAdminListResponse)
def list_comments_for_moderation(
    comment_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentAdminListResponse:
    if comment_status is not None and comment_status not in {
        "pending", "approved", "rejected", "hidden", "reported", "spam"
    }:
        raise HTTPException(status_code=422, detail="Invalid comment status")
    statement = select(NewsComment)
    count_statement = select(func.count(NewsComment.id))
    if comment_status is not None:
        statement = statement.where(NewsComment.status == comment_status)
        count_statement = count_statement.where(NewsComment.status == comment_status)
    total = int(db.scalar(count_statement) or 0)
    comments = db.scalars(
        statement.order_by(desc(NewsComment.created_at), desc(NewsComment.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return NewsCommentAdminListResponse(
        items=[_admin_response(db, comment) for comment in comments],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/comments/manage/{comment_id}", response_model=NewsCommentAdminResponse)
def moderate_comment(
    comment_id: str,
    payload: NewsCommentModerationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentAdminResponse:
    comment = db.scalar(
        select(NewsComment)
        .where(NewsComment.id == comment_id)
        .with_for_update()
    )
    if comment is None:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.author_user_id == user.id:
        raise HTTPException(status_code=403, detail="A moderator cannot decide on their own comment")
    reason = payload.reason.strip() if payload.reason else None
    if payload.status in {"rejected", "hidden", "spam"} and (reason is None or len(reason) < 10):
        raise HTTPException(status_code=422, detail="A meaningful moderation reason is required")
    if payload.status == "approved" and reason is None:
        reason = "Approved by newsroom moderator."

    previous_status = comment.status
    comment.status = payload.status
    comment.moderation_reason = reason if payload.status != "approved" else None
    comment.moderated_by_user_id = user.id
    comment.moderated_at = utc_now()
    reports_resolution = "dismissed" if payload.status == "approved" else "actioned"
    db.execute(
        update(NewsCommentReport)
        .where(
            NewsCommentReport.comment_id == comment.id,
            NewsCommentReport.status == "open",
        )
        .values(
            status=reports_resolution,
            reviewed_by_user_id=user.id,
            reviewed_at=utc_now(),
        )
    )
    if payload.status == "approved":
        comment.report_count = 0
    _comment_event(
        db,
        comment=comment,
        actor=user,
        event_type="moderated",
        from_status=previous_status,
        to_status=payload.status,
        reason=reason,
    )
    _audit(
        db,
        request=request,
        actor=user,
        action="comments.moderated",
        comment=comment,
        metadata={"from_status": previous_status, "to_status": payload.status},
    )
    if previous_status != payload.status:
        title_by_status = {
            "approved": "دیدگاه شما تأیید و منتشر شد",
            "rejected": "دیدگاه شما تأیید نشد",
            "hidden": "دیدگاه شما پنهان شد",
            "spam": "دیدگاه شما به‌عنوان هرزنامه علامت‌گذاری شد",
        }
        summary_by_status = {
            "approved": "دیدگاه شما پس از بررسی تحریریه تأیید و در صفحهٔ خبر نمایش داده شد.",
            "rejected": "دیدگاه شما پس از بررسی تحریریه تأیید نشد.",
            "hidden": "دیدگاه شما پس از بررسی ناظر از نمایش عمومی خارج شد.",
            "spam": "دیدگاه شما پس از بررسی ناظر به‌عنوان هرزنامه طبقه‌بندی شد.",
        }
        message = summary_by_status[payload.status]
        if reason and payload.status != "approved":
            message += " دلیل ثبت‌شده: " + reason
        if payload.status in {"rejected", "hidden", "spam"}:
            message += " در صورت مخالفت می‌توانید از صفحهٔ دیدگاه‌های من درخواست بازبینی ثبت کنید."
        _notify_comment_author(
            db,
            comment=comment,
            actor=user,
            title=title_by_status[payload.status],
            message=message,
        )
    db.commit()
    db.refresh(comment)
    return _admin_response(db, comment)


@router.get("/comments/manage/reports", response_model=NewsCommentReportListResponse)
def list_comment_reports(
    report_status: str = Query(default="open", alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentReportListResponse:
    if report_status not in {"open", "dismissed", "actioned"}:
        raise HTTPException(status_code=422, detail="Invalid report status")
    total = int(
        db.scalar(
            select(func.count(NewsCommentReport.id)).where(
                NewsCommentReport.status == report_status
            )
        ) or 0
    )
    reports = db.scalars(
        select(NewsCommentReport)
        .where(NewsCommentReport.status == report_status)
        .order_by(desc(NewsCommentReport.created_at), desc(NewsCommentReport.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return NewsCommentReportListResponse(
        items=[_report_response(db, report) for report in reports],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/comments/manage/appeals", response_model=list[NewsCommentAppealResponse])
def list_comment_appeals(
    appeal_status: str = Query(default="pending", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> list[NewsCommentAppealResponse]:
    if appeal_status not in {"pending", "accepted", "rejected"}:
        raise HTTPException(status_code=422, detail="Invalid appeal status")
    appeals = db.scalars(
        select(NewsCommentAppeal)
        .where(NewsCommentAppeal.status == appeal_status)
        .order_by(NewsCommentAppeal.created_at.asc())
        .limit(limit)
    ).all()
    return [_appeal_response(db, appeal) for appeal in appeals]


@router.get(
    "/comments/manage/{comment_id}",
    response_model=NewsCommentAdminResponse,
)
def get_managed_comment(
    comment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentAdminResponse:
    comment = db.get(NewsComment, comment_id)
    if comment is None:
        raise HTTPException(status_code=404, detail="Comment not found")
    return _admin_response(db, comment)


@router.patch(
    "/comments/manage/appeals/{appeal_id}",
    response_model=NewsCommentAppealResponse,
)
def review_comment_appeal(
    appeal_id: str,
    payload: NewsCommentAppealModerationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MODERATE_PERMISSION)),
) -> NewsCommentAppealResponse:
    appeal = db.scalar(
        select(NewsCommentAppeal)
        .where(NewsCommentAppeal.id == appeal_id)
        .with_for_update()
    )
    if appeal is None:
        raise HTTPException(status_code=404, detail="Comment appeal not found")
    if appeal.status != "pending":
        raise HTTPException(status_code=409, detail="Comment appeal has already been reviewed")
    if appeal.appellant_user_id == user.id:
        raise HTTPException(status_code=403, detail="A moderator cannot review their own appeal")
    comment = db.scalar(
        select(NewsComment)
        .where(NewsComment.id == appeal.comment_id)
        .with_for_update()
    )
    if comment is None:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.moderated_by_user_id == user.id:
        raise HTTPException(
            status_code=403,
            detail="The original moderator cannot review an appeal against their own decision",
        )

    appeal.status = payload.status
    appeal.reviewer_user_id = user.id
    appeal.reviewer_note = payload.reviewer_note.strip()
    appeal.reviewed_at = utc_now()
    previous_status = comment.status
    if payload.status == "accepted":
        comment.status = "pending"
        comment.moderation_reason = None
        comment.moderated_by_user_id = None
        comment.moderated_at = None
    _comment_event(
        db,
        comment=comment,
        actor=user,
        event_type="appeal_resolved",
        from_status=previous_status,
        to_status=comment.status,
        reason=payload.reviewer_note.strip(),
    )
    _audit(
        db,
        request=request,
        actor=user,
        action="comments.appeal_reviewed",
        comment=comment,
        metadata={"appeal_id": appeal.id, "decision": payload.status},
    )
    _notify_comment_author(
        db,
        comment=comment,
        actor=user,
        title="نتیجهٔ اعتراض به دیدگاه شما",
        message=(
            "اعتراض شما پذیرفته شد و دیدگاه برای بررسی دوباره به صف تحریریه بازگشت؛ "
            "این به معنی انتشار خودکار نیست."
            if payload.status == "accepted"
            else "اعتراض شما پس از بررسی ناظر پذیرفته نشد. یادداشت ناظر: " + payload.reviewer_note.strip()
        ),
    )
    db.commit()
    db.refresh(appeal)
    return _appeal_response(db, appeal)
