from sqlalchemy import and_, desc, select
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_roles
from app.models import HomepageSection, HomepageSettings, NewsArticle, NewsCategory, NewsVersion, User, utc_now
from app.schemas import (
    HomepageLayoutResponse,
    HomepageLayoutUpdate,
    HomepagePublicResponse,
    HomepagePublicSectionResponse,
    HomepageSectionResponse,
    HomepageSectionAdminResponse,
    HomepageStoryResponse,
)


router = APIRouter(prefix="/api/homepage", tags=["homepage"])

PUBLIC_ARTICLE_STATES = (
    "published", "correction_draft", "correction_submitted",
    "correction_approved", "correction_revision_required", "correction_rejected",
)


def _settings(db: Session) -> HomepageSettings | None:
    return db.get(HomepageSettings, "default")


def _layout_section_response(section: HomepageSection) -> HomepageSectionResponse:
    return HomepageSectionResponse(
        id=section.id,
        section_key=section.section_key,
        title=section.title,
        section_type=section.section_type,
        category_id=section.category_id,
        selected_article_ids=section.selected_article_ids or [],
        display_order=section.display_order,
        story_limit=section.story_limit,
        is_visible=section.is_visible,
        starts_at=section.starts_at,
        ends_at=section.ends_at,
        theme=section.theme,
        breaking_priority=section.breaking_priority,
        created_at=section.created_at,
        updated_at=section.updated_at,
    )


def _layout_response(db: Session) -> HomepageLayoutResponse:
    settings = _settings(db)
    sections = db.scalars(
        select(HomepageSection).order_by(HomepageSection.display_order, HomepageSection.section_key)
    ).all()
    return HomepageLayoutResponse(
        theme=settings.theme if settings else "editorial",
        sections=[
            HomepageSectionAdminResponse(
                **_layout_section_response(section).model_dump(),
                selected_stories=_section_stories(db, section),
            )
            for section in sections
        ],
    )


def _published_story_query():
    return (
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
    )


def _story_response(article: NewsArticle, version: NewsVersion) -> HomepageStoryResponse:
    return HomepageStoryResponse(
        id=article.id,
        slug=article.slug,
        title=version.title,
        subtitle=version.subtitle,
        summary=version.summary,
        category_id=article.category_id,
        published_at=article.published_at,
        version_number=version.version_number,
    )


def _section_stories(db: Session, section: HomepageSection) -> list[HomepageStoryResponse]:
    # An enabled breaking-news strip must never label an ordinary latest story as breaking.
    if section.section_type == "breaking" and not section.selected_article_ids:
        return []
    base = _published_story_query()
    if section.selected_article_ids:
        rows = db.execute(base.where(NewsArticle.id.in_(section.selected_article_ids))).all()
        by_id = {article.id: (article, version) for article, version in rows}
        return [
            _story_response(*by_id[article_id])
            for article_id in section.selected_article_ids[:section.story_limit]
            if article_id in by_id
        ]
    if section.section_type == "category":
        if not section.category_id:
            return []
        base = base.where(NewsArticle.category_id == section.category_id)
    rows = db.execute(
        base.order_by(desc(NewsArticle.published_at)).limit(section.story_limit)
    ).all()
    return [_story_response(article, version) for article, version in rows]


@router.get("/public", response_model=HomepagePublicResponse)
def get_public_homepage(db: Session = Depends(get_db)) -> HomepagePublicResponse:
    now = utc_now()
    sections = db.scalars(
        select(HomepageSection).where(
            HomepageSection.is_visible.is_(True),
            (HomepageSection.starts_at.is_(None) | (HomepageSection.starts_at <= now)),
            (HomepageSection.ends_at.is_(None) | (HomepageSection.ends_at > now)),
        ).order_by(HomepageSection.display_order, HomepageSection.section_key)
    ).all()
    settings = _settings(db)
    return HomepagePublicResponse(
        theme=settings.theme if settings else "editorial",
        sections=[
            HomepagePublicSectionResponse(
                **_layout_section_response(section).model_dump(),
                stories=_section_stories(db, section),
            )
            for section in sections
        ],
    )


@router.get("/layout", response_model=HomepageLayoutResponse)
def get_homepage_layout(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> HomepageLayoutResponse:
    return _layout_response(db)


@router.put("/layout", response_model=HomepageLayoutResponse)
def update_homepage_layout(
    payload: HomepageLayoutUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> HomepageLayoutResponse:
    keys = [section.section_key for section in payload.sections]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=422, detail="Homepage section keys must be unique")

    existing = db.scalars(select(HomepageSection).with_for_update()).all()
    existing_by_id = {section.id: section for section in existing}
    existing_by_key = {section.section_key: section for section in existing}
    retained_ids: set[str] = set()
    now = utc_now()

    for item in payload.sections:
        if item.starts_at and item.starts_at.tzinfo is None:
            raise HTTPException(status_code=422, detail="Section start time must include a timezone")
        if item.ends_at and item.ends_at.tzinfo is None:
            raise HTTPException(status_code=422, detail="Section end time must include a timezone")
        if item.starts_at and item.ends_at and item.ends_at <= item.starts_at:
            raise HTTPException(status_code=422, detail="Section end time must be after its start time")
        if len(item.selected_article_ids) != len(set(item.selected_article_ids)):
            raise HTTPException(status_code=422, detail="Selected article IDs must be unique")
        if len(item.selected_article_ids) > item.story_limit:
            raise HTTPException(status_code=422, detail="Selected stories cannot exceed the section story limit")

        if item.section_type == "category":
            category = db.get(NewsCategory, item.category_id) if item.category_id else None
            if category is None or not category.is_active:
                raise HTTPException(status_code=422, detail="Category sections require an active category")
        elif item.category_id is not None:
            raise HTTPException(status_code=422, detail="Only category sections may specify a category")

        if item.selected_article_ids:
            rows = db.scalars(select(NewsArticle).where(
                NewsArticle.id.in_(item.selected_article_ids),
                NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
                NewsArticle.published_version_number.is_not(None),
                NewsArticle.published_at.is_not(None),
            )).all()
            if {row.id for row in rows} != set(item.selected_article_ids):
                raise HTTPException(status_code=422, detail="Every selected homepage story must have a currently published version")

        if item.id:
            section = existing_by_id.get(item.id)
            if section is None:
                raise HTTPException(status_code=404, detail="Homepage section not found")
        else:
            # The stable section key is also an upsert key for clients replacing a whole layout.
            section = existing_by_key.get(item.section_key)
            if section is None:
                section = HomepageSection(
                    section_key=item.section_key,
                    title=item.title,
                    section_type=item.section_type,
                    selected_article_ids=[],
                    created_by_user_id=user.id,
                    created_at=now,
                    updated_at=now,
                )
                db.add(section)
                db.flush()
                existing_by_id[section.id] = section
                existing_by_key[section.section_key] = section

        key_owner = existing_by_key.get(item.section_key)
        if key_owner is not None and key_owner.id != section.id:
            raise HTTPException(status_code=409, detail="Homepage section key is already assigned to another section")

        section.section_key = item.section_key
        section.title = item.title
        section.section_type = item.section_type
        section.category_id = item.category_id
        section.selected_article_ids = list(item.selected_article_ids)
        section.display_order = item.display_order
        section.story_limit = item.story_limit
        section.is_visible = item.is_visible
        section.starts_at = item.starts_at
        section.ends_at = item.ends_at
        section.theme = item.theme
        section.breaking_priority = item.breaking_priority
        section.updated_by_user_id = user.id
        section.updated_at = now
        retained_ids.add(section.id)

    removed_ids = [section.id for section in existing if section.id not in retained_ids]
    for section in existing:
        if section.id not in retained_ids:
            db.delete(section)

    settings = _settings(db)
    if settings is None:
        db.add(HomepageSettings(id="default", theme=payload.theme, updated_by_user_id=user.id))
    else:
        settings.theme = payload.theme
        settings.updated_by_user_id = user.id
        settings.updated_at = now

    add_audit_event(
        db,
        action="homepage.layout.updated",
        resource_type="homepage_layout",
        resource_id="default",
        actor_user_id=user.id,
        metadata={"theme": payload.theme, "section_count": len(payload.sections), "removed_section_ids": removed_ids},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return _layout_response(db)
