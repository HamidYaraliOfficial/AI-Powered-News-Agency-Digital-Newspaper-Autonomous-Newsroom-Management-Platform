"""Add scheduling and append-oriented editorial lifecycle events."""

from alembic import op
import sqlalchemy as sa


revision = "0013_news_lifecycle"
down_revision = "0012_ai_task_execution_lease"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_articles",
        sa.Column("scheduled_publish_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "news_articles",
        sa.Column("scheduled_by_user_id", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "news_articles",
        sa.Column("retracted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("news_articles", sa.Column("retraction_note", sa.Text(), nullable=True))
    with op.batch_alter_table("news_articles") as batch_op:
        batch_op.create_foreign_key(
            "fk_news_articles_scheduled_by_user",
            "users",
            ["scheduled_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_news_articles_scheduled_publish_at",
            ["scheduled_publish_at"],
            unique=False,
        )

    op.create_table(
        "news_lifecycle_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('scheduled', 'scheduled_publish', 'schedule_cancelled', 'schedule_blocked', 'unpublished', 'correction_started', 'correction_published', 'retracted')",
            name="ck_news_lifecycle_event_type",
        ),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_lifecycle_events_article_id", "news_lifecycle_events", ["article_id"], unique=False)
    op.create_index("ix_news_lifecycle_article_created", "news_lifecycle_events", ["article_id", "created_at"], unique=False)
    op.create_index("ix_news_lifecycle_article_version", "news_lifecycle_events", ["article_id", "version_number"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_news_lifecycle_article_version", table_name="news_lifecycle_events")
    op.drop_index("ix_news_lifecycle_article_created", table_name="news_lifecycle_events")
    op.drop_index("ix_news_lifecycle_events_article_id", table_name="news_lifecycle_events")
    op.drop_table("news_lifecycle_events")
    with op.batch_alter_table("news_articles") as batch_op:
        batch_op.drop_index("ix_news_articles_scheduled_publish_at")
        batch_op.drop_constraint("fk_news_articles_scheduled_by_user", type_="foreignkey")
        batch_op.drop_column("retraction_note")
        batch_op.drop_column("retracted_at")
        batch_op.drop_column("scheduled_by_user_id")
        batch_op.drop_column("scheduled_publish_at")
