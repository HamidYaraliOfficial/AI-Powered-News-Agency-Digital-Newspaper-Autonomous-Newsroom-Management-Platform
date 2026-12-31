"""Add private in-app user notifications."""

from alembic import op
import sqlalchemy as sa


revision = "0018_user_notifications"
down_revision = "0017_editorial_assign"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_notifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("recipient_user_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("notification_type", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("action_url", sa.String(length=500), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "notification_type IN ('assignment_created', 'assignment_status_changed', 'assignment_cancelled')",
            name="ck_user_notification_type",
        ),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_user_notifications_recipient_user_id",
        "user_notifications",
        ["recipient_user_id"],
    )
    op.create_index(
        "ix_user_notifications_recipient_read_created",
        "user_notifications",
        ["recipient_user_id", "read_at", "created_at"],
    )
    op.create_index(
        "ix_user_notifications_resource",
        "user_notifications",
        ["resource_type", "resource_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_user_notifications_resource", table_name="user_notifications")
    op.drop_index("ix_user_notifications_recipient_read_created", table_name="user_notifications")
    op.drop_index("ix_user_notifications_recipient_user_id", table_name="user_notifications")
    op.drop_table("user_notifications")
