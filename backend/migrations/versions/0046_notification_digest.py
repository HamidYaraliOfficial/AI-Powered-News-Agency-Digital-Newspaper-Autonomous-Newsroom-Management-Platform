"""Add opt-in daily notification digest delivery ledger."""

from alembic import op
import sqlalchemy as sa


revision = "0046_notification_digest"
down_revision = "0045_staff_message_mentions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("notification_preferences") as batch:
        batch.add_column(
            sa.Column(
                "daily_digest_notifications",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.alter_column(
            "daily_digest_notifications",
            existing_type=sa.Boolean(),
            server_default=None,
        )

    op.create_table(
        "notification_digest_deliveries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("period_key", sa.String(length=10), nullable=False),
        sa.Column("notification_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'delivery_unknown', 'cancelled')",
            name="ck_notification_digest_delivery_status",
        ),
        sa.CheckConstraint("notification_count >= 0", name="ck_notification_digest_count"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "period_key", name="uq_notification_digest_user_period"),
    )
    op.create_index(
        "ix_notification_digest_delivery_due",
        "notification_digest_deliveries",
        ["status", "next_attempt_at", "lease_until"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notification_digest_delivery_due",
        table_name="notification_digest_deliveries",
    )
    op.drop_table("notification_digest_deliveries")
    with op.batch_alter_table("notification_preferences") as batch:
        batch.drop_column("daily_digest_notifications")
