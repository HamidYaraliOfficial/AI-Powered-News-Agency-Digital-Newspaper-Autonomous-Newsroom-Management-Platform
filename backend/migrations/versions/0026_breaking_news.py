"""Add scheduled breaking-news items and severity levels."""

from alembic import op
import sqlalchemy as sa


revision = "0026_breaking_news"
down_revision = "0025_reporter_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "breaking_news_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="urgent"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("internal_note", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("priority IN ('normal', 'important', 'urgent', 'critical')", name="ck_breaking_news_priority"),
        sa.CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="ck_breaking_news_time_window"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_breaking_news_active_window", "breaking_news_items", ["is_active", "starts_at", "ends_at"])
    op.create_index("ix_breaking_news_article", "breaking_news_items", ["article_id"])
    with op.batch_alter_table("breaking_news_items") as batch:
        batch.alter_column("priority", existing_type=sa.String(length=16), server_default=None)
        batch.alter_column("is_active", existing_type=sa.Boolean(), server_default=None)
        batch.alter_column("starts_at", existing_type=sa.DateTime(timezone=True), server_default=None)
        batch.alter_column("created_at", existing_type=sa.DateTime(timezone=True), server_default=None)
        batch.alter_column("updated_at", existing_type=sa.DateTime(timezone=True), server_default=None)


def downgrade() -> None:
    op.drop_index("ix_breaking_news_article", table_name="breaking_news_items")
    op.drop_index("ix_breaking_news_active_window", table_name="breaking_news_items")
    op.drop_table("breaking_news_items")
