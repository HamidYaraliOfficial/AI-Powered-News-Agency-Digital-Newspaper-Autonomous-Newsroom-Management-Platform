"""Add an execution lease to durable AI agent tasks."""

from alembic import op
import sqlalchemy as sa


revision = "0012_ai_task_execution_lease"
down_revision = "0011_ai_agent_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_agent_tasks",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_ai_agent_tasks_status_lease",
        "ai_agent_tasks",
        ["status", "lease_expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ai_agent_tasks_status_lease", table_name="ai_agent_tasks")
    op.drop_column("ai_agent_tasks", "lease_expires_at")
