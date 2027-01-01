"""Add persistent progressive account-login lockout state."""

from alembic import op
import sqlalchemy as sa


revision = "0040_account_login_lockout"
down_revision = "0039_newsletter_delivery_unknown"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("login_failed_attempts", sa.Integer(), server_default="0", nullable=False)
        )
        batch.add_column(sa.Column("login_locked_until", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("login_last_failed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_check_constraint(
            "ck_users_login_failed_attempts",
            "login_failed_attempts >= 0",
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_users_login_failed_attempts", type_="check")
        batch.drop_column("login_last_failed_at")
        batch.drop_column("login_locked_until")
        batch.drop_column("login_failed_attempts")
