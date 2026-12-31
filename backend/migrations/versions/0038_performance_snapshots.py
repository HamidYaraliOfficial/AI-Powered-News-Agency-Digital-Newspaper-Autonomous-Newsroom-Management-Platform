"""Add immutable newsroom performance report snapshots."""

from alembic import op
import sqlalchemy as sa


revision = "0038_performance_snapshots"
down_revision = "0037_ai_agent_model_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "editorial_performance_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("metrics_digest", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("window_days IN (7, 30, 90)", name="ck_editorial_snapshot_window"),
        sa.CheckConstraint("length(metrics_digest) = 64", name="ck_editorial_snapshot_digest"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_editorial_performance_snapshots_created",
        "editorial_performance_snapshots",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_editorial_performance_snapshots_window",
        "editorial_performance_snapshots",
        ["window_days", "generated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_editorial_performance_snapshots_window",
        table_name="editorial_performance_snapshots",
    )
    op.drop_index(
        "ix_editorial_performance_snapshots_created",
        table_name="editorial_performance_snapshots",
    )
    op.drop_table("editorial_performance_snapshots")
