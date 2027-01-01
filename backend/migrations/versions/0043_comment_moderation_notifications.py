"""Add private comment moderation notifications and per-user preference."""

from alembic import op
import sqlalchemy as sa


revision = "0043_comment_moderation_notifications"
down_revision = "0042_news_comment_user_blocks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("notification_preferences") as batch:
        batch.add_column(
            sa.Column(
                "comment_notifications",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.alter_column(
            "comment_notifications",
            existing_type=sa.Boolean(),
            server_default=None,
        )

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ("
            "'assignment_created', 'assignment_status_changed', 'assignment_cancelled', "
            "'feedback_assigned', 'staff_message_received', "
            "'breaking_news_created', 'breaking_news_updated', "
            "'comment_moderation_update'"
            ")",
        )


def downgrade() -> None:
    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ("
            "'assignment_created', 'assignment_status_changed', 'assignment_cancelled', "
            "'feedback_assigned', 'staff_message_received', "
            "'breaking_news_created', 'breaking_news_updated'"
            ")",
        )

    with op.batch_alter_table("notification_preferences") as batch:
        batch.drop_column("comment_notifications")
