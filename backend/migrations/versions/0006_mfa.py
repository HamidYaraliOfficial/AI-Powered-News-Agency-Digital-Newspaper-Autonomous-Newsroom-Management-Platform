"""Add TOTP MFA, recovery codes and one-time login challenges."""

from alembic import op
import sqlalchemy as sa


revision = "0006_mfa"
down_revision = "0005_auth_action_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("users", sa.Column("mfa_secret_ciphertext", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("mfa_pending_secret_ciphertext", sa.Text(), nullable=True))
    op.add_column(
        "users",
        sa.Column("mfa_pending_created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "mfa_recovery_codes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index("ix_mfa_recovery_codes_user_id", "mfa_recovery_codes", ["user_id"], unique=False)
    op.create_index(
        "ix_mfa_recovery_codes_user_used",
        "mfa_recovery_codes",
        ["user_id", "used_at"],
        unique=False,
    )
    op.create_index("ix_mfa_recovery_codes_token_digest", "mfa_recovery_codes", ["token_digest"], unique=True)
    op.create_table(
        "mfa_login_challenges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("failed_attempts >= 0", name="ck_mfa_login_challenge_attempts"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mfa_login_challenges_user_id", "mfa_login_challenges", ["user_id"], unique=False)
    op.create_index(
        "ix_mfa_login_challenges_user_expires",
        "mfa_login_challenges",
        ["user_id", "expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_mfa_login_challenges_user_expires", table_name="mfa_login_challenges")
    op.drop_index("ix_mfa_login_challenges_user_id", table_name="mfa_login_challenges")
    op.drop_table("mfa_login_challenges")
    op.drop_index("ix_mfa_recovery_codes_token_digest", table_name="mfa_recovery_codes")
    op.drop_index("ix_mfa_recovery_codes_user_used", table_name="mfa_recovery_codes")
    op.drop_index("ix_mfa_recovery_codes_user_id", table_name="mfa_recovery_codes")
    op.drop_table("mfa_recovery_codes")
    op.drop_column("users", "mfa_pending_created_at")
    op.drop_column("users", "mfa_pending_secret_ciphertext")
    op.drop_column("users", "mfa_secret_ciphertext")
    op.drop_column("users", "mfa_enabled")
