"""Add news, version, approval, category and source tables."""

from alembic import op
import sqlalchemy as sa


revision = "0002_newsroom_cms"
down_revision = "0001_identity_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_categories",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_categories_slug", "news_categories", ["slug"], unique=True)

    op.create_table(
        "news_articles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("subtitle", sa.String(length=500), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("category_id", sa.String(length=36), nullable=True),
        sa.Column("author_user_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_version_number", sa.Integer(), nullable=False),
        sa.Column("published_version_number", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["category_id"], ["news_categories.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_articles_slug", "news_articles", ["slug"], unique=True)
    op.create_index("ix_news_articles_author_user_id", "news_articles", ["author_user_id"], unique=False)
    op.create_index("ix_news_articles_category_id", "news_articles", ["category_id"], unique=False)
    op.create_index("ix_news_articles_status", "news_articles", ["status"], unique=False)
    op.create_index(
        "ix_news_articles_status_created",
        "news_articles",
        ["status", "created_at"],
        unique=False,
    )

    op.create_table(
        "news_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("subtitle", sa.String(length=500), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("edit_note", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version_number > 0", name="ck_news_version_positive"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("article_id", "version_number", name="uq_news_version_number"),
    )
    op.create_index("ix_news_versions_article_id", "news_versions", ["article_id"], unique=False)
    op.create_index(
        "ix_news_versions_created_by_user_id",
        "news_versions",
        ["created_by_user_id"],
        unique=False,
    )

    op.create_table(
        "news_approvals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("approver_user_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "decision IN ('approved', 'revision_required', 'rejected')",
            name="ck_news_approval_decision",
        ),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_news_approvals_approver_user_id",
        "news_approvals",
        ["approver_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_news_approvals_article_version",
        "news_approvals",
        ["article_id", "version_number"],
        unique=False,
    )

    op.create_table(
        "news_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=250), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_sources_article_id", "news_sources", ["article_id"], unique=False)
    op.create_index(
        "ix_news_sources_created_by_user_id",
        "news_sources",
        ["created_by_user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_news_sources_created_by_user_id", table_name="news_sources")
    op.drop_index("ix_news_sources_article_id", table_name="news_sources")
    op.drop_table("news_sources")

    op.drop_index("ix_news_approvals_article_version", table_name="news_approvals")
    op.drop_index("ix_news_approvals_approver_user_id", table_name="news_approvals")
    op.drop_table("news_approvals")

    op.drop_index("ix_news_versions_created_by_user_id", table_name="news_versions")
    op.drop_index("ix_news_versions_article_id", table_name="news_versions")
    op.drop_table("news_versions")

    op.drop_index("ix_news_articles_status_created", table_name="news_articles")
    op.drop_index("ix_news_articles_status", table_name="news_articles")
    op.drop_index("ix_news_articles_category_id", table_name="news_articles")
    op.drop_index("ix_news_articles_author_user_id", table_name="news_articles")
    op.drop_index("ix_news_articles_slug", table_name="news_articles")
    op.drop_table("news_articles")

    op.drop_index("ix_news_categories_slug", table_name="news_categories")
    op.drop_table("news_categories")
