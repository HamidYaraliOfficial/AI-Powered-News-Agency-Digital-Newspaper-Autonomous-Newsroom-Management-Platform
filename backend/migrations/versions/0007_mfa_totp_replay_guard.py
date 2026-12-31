"""Persist the last accepted TOTP counter to prevent code replay."""

from alembic import op
import sqlalchemy as sa


revision = "0007_mfa_totp_replay_guard"
down_revision = "0006_mfa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("mfa_last_counter", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "mfa_last_counter")
