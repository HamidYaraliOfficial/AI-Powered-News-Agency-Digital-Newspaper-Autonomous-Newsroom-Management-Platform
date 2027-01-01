"""Add membership-scoped staff message mentions."""

from alembic import op
import sqlalchemy as sa


revision = "0045_staff_message_mentions"
down_revision = "0044_staff_invites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_message_mentions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("message_id", sa.String(length=36), nullable=False),
        sa.Column("thread_id", sa.String(length=36), nullable=False),
        sa.Column("mentioned_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["staff_messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["thread_id"], ["staff_message_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mentioned_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "message_id",
            "mentioned_user_id",
            name="uq_staff_message_mention_recipient",
        ),
    )
    op.create_index(
        "ix_staff_message_mentions_recipient_created",
        "staff_message_mentions",
        ["mentioned_user_id", "created_at"],
    )

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ("
            "'assignment_created', 'assignment_status_changed', 'assignment_cancelled', "
            "'feedback_assigned', 'staff_message_received', 'staff_message_mention', "
            "'breaking_news_created', 'breaking_news_updated', 'comment_moderation_update'"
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
            "'breaking_news_created', 'breaking_news_updated', 'comment_moderation_update'"
            ")",
        )

    op.drop_index(
        "ix_staff_message_mentions_recipient_created",
        table_name="staff_message_mentions",
    )
    op.drop_table("staff_message_mentions")
