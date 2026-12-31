"""Add versioned news content type and editorial tags for advanced discovery."""

from alembic import op
import sqlalchemy as sa


revision = "0024_news_search_facets"
down_revision = "0023_homepage_composer"
branch_labels = None
depends_on = None

CONTENT_TYPES = (
    "news", "report", "analysis", "opinion", "interview", "feature",
    "investigative", "photo_gallery", "video", "podcast", "announcement", "newsletter",
)


def upgrade() -> None:
    with op.batch_alter_table("news_versions") as batch:
        batch.add_column(
            sa.Column("content_type", sa.String(length=32), nullable=False, server_default="news")
        )
        batch.create_check_constraint(
            "ck_news_versions_content_type",
            "content_type IN ('news', 'report', 'analysis', 'opinion', 'interview', 'feature', 'investigative', 'photo_gallery', 'video', 'podcast', 'announcement', 'newsletter')",
        )
        batch.alter_column(
            "content_type",
            existing_type=sa.String(length=32),
            server_default=None,
        )

    op.create_table(
        "news_tags",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_news_tags_slug"),
    )
    op.create_index("ix_news_tags_name", "news_tags", ["name"])
    op.create_table(
        "news_version_tags",
        sa.Column("version_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["news_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["news_tags.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("version_id", "tag_id"),
    )
    op.create_index("ix_news_version_tags_tag_id", "news_version_tags", ["tag_id"])


def downgrade() -> None:
    op.drop_index("ix_news_version_tags_tag_id", table_name="news_version_tags")
    op.drop_table("news_version_tags")
    op.drop_index("ix_news_tags_name", table_name="news_tags")
    op.drop_table("news_tags")
    with op.batch_alter_table("news_versions") as batch:
        batch.drop_constraint("ck_news_versions_content_type", type_="check")
        batch.drop_column("content_type")
