"""Add audited manual resolution for ambiguous daily digest delivery."""

from alembic import op
import sqlalchemy as sa


revision = "0047_digest_review"
down_revision = "0046_notification_digest"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("notification_digest_deliveries") as batch:
        batch.add_column(sa.Column("manual_resolution", sa.String(length=24), nullable=True))
        batch.add_column(sa.Column("reviewed_by_user_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("review_note", sa.String(length=1200), nullable=True))
        batch.create_foreign_key(
            "fk_notification_digest_reviewed_by_user",
            "users",
            ["reviewed_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_check_constraint(
            "ck_notification_digest_manual_resolution",
            "manual_resolution IS NULL OR manual_resolution IN ('confirmed_sent', 'confirmed_not_sent')",
        )
        batch.create_check_constraint(
            "ck_notification_digest_review_complete",
            "(manual_resolution IS NULL AND reviewed_at IS NULL AND review_note IS NULL) OR "
            "(manual_resolution IS NOT NULL AND reviewed_at IS NOT NULL AND review_note IS NOT NULL)",
        )


def downgrade() -> None:
    with op.batch_alter_table("notification_digest_deliveries") as batch:
        batch.drop_constraint("ck_notification_digest_review_complete", type_="check")
        batch.drop_constraint("ck_notification_digest_manual_resolution", type_="check")
        batch.drop_constraint("fk_notification_digest_reviewed_by_user", type_="foreignkey")
        batch.drop_column("review_note")
        batch.drop_column("reviewed_at")
        batch.drop_column("reviewed_by_user_id")
        batch.drop_column("manual_resolution")
