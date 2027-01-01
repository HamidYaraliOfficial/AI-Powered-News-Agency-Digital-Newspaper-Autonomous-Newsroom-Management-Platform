"""Add moderated newsroom comments, reports and appeals."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0041_news_comments"
down_revision = "0040_account_login_lockout"
branch_labels = None
depends_on = None


COMMENT_PERMISSIONS = (
    ("comments.create", "comments", "create", "Create and edit own newsroom comments"),
    ("comments.report", "comments", "report", "Report a newsroom comment"),
    ("comments.appeal", "comments", "appeal", "Appeal a moderation decision on own comment"),
    ("comments.moderate", "comments", "moderate", "Review reports and moderate comments"),
)

ROLE_GRANTS = {
    "reader": ("comments.create", "comments.report", "comments.appeal"),
    "reporter": ("comments.create", "comments.report", "comments.appeal"),
    "section_editor": (
        "comments.create", "comments.report", "comments.appeal", "comments.moderate"
    ),
    "fact_checker": ("comments.create", "comments.report", "comments.appeal"),
    "legal_reviewer": ("comments.create", "comments.report", "comments.appeal"),
    "editor_in_chief": (
        "comments.create", "comments.report", "comments.appeal", "comments.moderate"
    ),
    "super_admin": tuple(item[0] for item in COMMENT_PERMISSIONS),
}


def upgrade() -> None:
    op.create_table(
        "news_comments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("author_user_id", sa.String(length=36), nullable=True),
        sa.Column("parent_id", sa.String(length=36), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("report_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("moderation_reason", sa.Text(), nullable=True),
        sa.Column("moderated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("moderated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'hidden', 'reported', 'spam')",
            name="ck_news_comments_status",
        ),
        sa.CheckConstraint("report_count >= 0", name="ck_news_comments_report_count"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["parent_id"], ["news_comments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["moderated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_news_comments_article_status_created",
        "news_comments",
        ["article_id", "status", "created_at"],
    )
    op.create_index(
        "ix_news_comments_author_created",
        "news_comments",
        ["author_user_id", "created_at"],
    )
    op.create_index(
        "ix_news_comments_parent_status",
        "news_comments",
        ["parent_id", "status"],
    )

    op.create_table(
        "news_comment_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("comment_id", sa.String(length=36), nullable=False),
        sa.Column("reporter_user_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.String(length=24), nullable=False),
        sa.Column("details", sa.String(length=1000), nullable=True),
        sa.Column("status", sa.String(length=12), server_default="open", nullable=False),
        sa.Column("reviewed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reason IN ('spam', 'abuse', 'threat', 'privacy', 'misinformation', 'other')",
            name="ck_news_comment_reports_reason",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'dismissed', 'actioned')",
            name="ck_news_comment_reports_status",
        ),
        sa.ForeignKeyConstraint(["comment_id"], ["news_comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reporter_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("comment_id", "reporter_user_id", name="uq_news_comment_reporter"),
    )
    op.create_index(
        "ix_news_comment_reports_status_created",
        "news_comment_reports",
        ["status", "created_at"],
    )

    op.create_table(
        "news_comment_appeals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("comment_id", sa.String(length=36), nullable=False),
        sa.Column("appellant_user_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.String(length=1200), nullable=False),
        sa.Column("status", sa.String(length=12), server_default="pending", nullable=False),
        sa.Column("reviewer_user_id", sa.String(length=36), nullable=True),
        sa.Column("reviewer_note", sa.String(length=1200), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected')",
            name="ck_news_comment_appeals_status",
        ),
        sa.ForeignKeyConstraint(["comment_id"], ["news_comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["appellant_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("comment_id", "appellant_user_id", name="uq_news_comment_appeal_user"),
    )
    op.create_index(
        "ix_news_comment_appeals_status_created",
        "news_comment_appeals",
        ["status", "created_at"],
    )

    op.create_table(
        "news_comment_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("comment_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=16), nullable=True),
        sa.Column("to_status", sa.String(length=16), nullable=True),
        sa.Column("reason", sa.String(length=1200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["comment_id"], ["news_comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_news_comment_events_comment_created",
        "news_comment_events",
        ["comment_id", "created_at"],
    )

    connection = op.get_bind()
    permission_ids = {}
    for slug, resource, action, description in COMMENT_PERMISSIONS:
        permission_id = str(uuid4())
        permission_ids[slug] = permission_id
        connection.execute(
            sa.text(
                "INSERT INTO permissions (id, slug, resource, action, description) "
                "VALUES (:id, :slug, :resource, :action, :description)"
            ),
            {
                "id": permission_id,
                "slug": slug,
                "resource": resource,
                "action": action,
                "description": description,
            },
        )

    for role_slug, permission_slugs in ROLE_GRANTS.items():
        role_id = connection.execute(
            sa.text("SELECT id FROM roles WHERE slug = :slug AND is_active = TRUE"),
            {"slug": role_slug},
        ).scalar()
        if role_id is None:
            continue
        for permission_slug in permission_slugs:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id, created_at) "
                    "VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"
            ),
                {"role_id": role_id, "permission_id": permission_ids[permission_slug]},
            )


def downgrade() -> None:
    connection = op.get_bind()
    permission_slugs = [item[0] for item in COMMENT_PERMISSIONS]
    permission_ids = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug IN :slugs").bindparams(
            sa.bindparam("slugs", expanding=True)
        ),
        {"slugs": permission_slugs},
    ).scalars().all()
    if permission_ids:
        connection.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id IN :ids").bindparams(
                sa.bindparam("ids", expanding=True)
            ),
            {"ids": permission_ids},
        )
        connection.execute(
            sa.text("DELETE FROM permissions WHERE id IN :ids").bindparams(
                sa.bindparam("ids", expanding=True)
            ),
            {"ids": permission_ids},
        )

    op.drop_index("ix_news_comment_events_comment_created", table_name="news_comment_events")
    op.drop_table("news_comment_events")
    op.drop_index("ix_news_comment_appeals_status_created", table_name="news_comment_appeals")
    op.drop_table("news_comment_appeals")
    op.drop_index("ix_news_comment_reports_status_created", table_name="news_comment_reports")
    op.drop_table("news_comment_reports")
    op.drop_index("ix_news_comments_parent_status", table_name="news_comments")
    op.drop_index("ix_news_comments_author_created", table_name="news_comments")
    op.drop_index("ix_news_comments_article_status_created", table_name="news_comments")
    op.drop_table("news_comments")
