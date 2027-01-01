"""Add digest-only, expiring newsroom staff invitations."""

from alembic import op
import sqlalchemy as sa


revision = "0044_staff_invites"
down_revision = "0043_comment_notifs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role_id", sa.String(length=36), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(length=1200), nullable=True),
        sa.Column("delivery_status", sa.String(length=12), server_default="sending", nullable=False),
        sa.Column("delivery_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "delivery_status IN ('sending', 'sent', 'failed', 'unknown')",
            name="ck_staff_invitations_delivery_status",
        ),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest", name="uq_staff_invitations_token_digest"),
    )
    op.create_index(
        "ix_staff_invitations_email",
        "staff_invitations",
        ["email"],
    )
    op.create_index(
        "ix_staff_invitations_email_created",
        "staff_invitations",
        ["email", "created_at"],
    )
    op.create_index(
        "ix_staff_invitations_pending_expiry",
        "staff_invitations",
        ["accepted_at", "revoked_at", "expires_at"],
    )
    op.create_index(
        "uq_staff_invites_one_open_per_email",
        "staff_invitations",
        ["email"],
        unique=True,
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
        sqlite_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_staff_invites_one_open_per_email", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_pending_expiry", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_email_created", table_name="staff_invitations")
    op.drop_index("ix_staff_invitations_email", table_name="staff_invitations")
    op.drop_table("staff_invitations")
