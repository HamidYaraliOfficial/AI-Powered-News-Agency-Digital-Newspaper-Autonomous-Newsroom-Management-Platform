"""Add breaking-news history and internal alert preferences."""

from alembic import op
import sqlalchemy as sa


revision = "0036_breaking_news_history"
down_revision = "0035_ai_task_stop_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("notification_preferences") as batch:
        batch.add_column(
            sa.Column("breaking_news_notifications", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch.alter_column(
            "breaking_news_notifications",
            existing_type=sa.Boolean(),
            server_default=None,
        )

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ('assignment_created', 'assignment_status_changed', "
            "'assignment_cancelled', 'feedback_assigned', 'staff_message_received', "
            "'breaking_news_created', 'breaking_news_updated')",
        )

    op.create_table(
        "breaking_news_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("breaking_news_item_id", sa.String(length=36), nullable=True),
        sa.Column("article_id", sa.String(length=36), nullable=True),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("before_state", sa.JSON(), nullable=True),
        sa.Column("after_state", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('created', 'updated', 'deactivated')",
            name="ck_breaking_news_event_type",
        ),
        sa.ForeignKeyConstraint(["breaking_news_item_id"], ["breaking_news_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_breaking_news_events_item_created",
        "breaking_news_events",
        ["breaking_news_item_id", "created_at"],
    )
    op.create_index(
        "ix_breaking_news_events_article_created",
        "breaking_news_events",
        ["article_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_breaking_news_events_article_created", table_name="breaking_news_events")
    op.drop_index("ix_breaking_news_events_item_created", table_name="breaking_news_events")
    op.drop_table("breaking_news_events")

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ('assignment_created', 'assignment_status_changed', "
            "'assignment_cancelled', 'feedback_assigned', 'staff_message_received')",
        )

    with op.batch_alter_table("notification_preferences") as batch:
        batch.drop_column("breaking_news_notifications")
