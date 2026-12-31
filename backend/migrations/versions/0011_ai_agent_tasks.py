"""Add agent catalog, encrypted tasks and durable execution attempts."""

from alembic import op
import sqlalchemy as sa


revision = "0011_ai_agent_tasks"
down_revision = "0010_ai_gateway_registry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_definitions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("system_prompt_ciphertext", sa.Text(), nullable=False),
        sa.Column("supported_tasks", sa.JSON(), nullable=False),
        sa.Column("allowed_roles", sa.JSON(), nullable=False),
        sa.Column("allowed_tools", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("prompt_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("prompt_version > 0", name="ck_ai_agent_prompt_version"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_ai_agent_definition_slug"),
    )
    op.create_table(
        "ai_agent_tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("correlation_id", sa.String(length=36), nullable=False),
        sa.Column("agent_id", sa.String(length=36), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("task_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("input_ciphertext", sa.Text(), nullable=False),
        sa.Column("input_digest", sa.String(length=64), nullable=False),
        sa.Column("output_ciphertext", sa.Text(), nullable=True),
        sa.Column("output_digest", sa.String(length=64), nullable=True),
        sa.Column("requires_human_review", sa.Boolean(), nullable=False),
        sa.Column("autonomy_level", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_ai_agent_task_status",
        ),
        sa.CheckConstraint("autonomy_level BETWEEN 0 AND 5", name="ck_ai_agent_task_autonomy"),
        sa.CheckConstraint("attempts >= 0", name="ck_ai_agent_task_attempts"),
        sa.ForeignKeyConstraint(["agent_id"], ["ai_agent_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("correlation_id"),
    )
    op.create_index("ix_ai_agent_tasks_owner_status", "ai_agent_tasks", ["requested_by_user_id", "status"], unique=False)
    op.create_index("ix_ai_agent_tasks_created", "ai_agent_tasks", ["created_at"], unique=False)

    op.create_table(
        "ai_agent_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=True),
        sa.Column("model_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'failed')",
            name="ck_ai_agent_run_status",
        ),
        sa.CheckConstraint("attempt_number > 0", name="ck_ai_agent_run_attempt"),
        sa.CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="ck_ai_agent_run_tokens"),
        sa.ForeignKeyConstraint(["model_id"], ["ai_models.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["provider_id"], ["ai_providers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["ai_agent_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "attempt_number", name="uq_ai_agent_run_attempt"),
    )
    op.create_index("ix_ai_agent_runs_created", "ai_agent_runs", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ai_agent_runs_created", table_name="ai_agent_runs")
    op.drop_table("ai_agent_runs")
    op.drop_index("ix_ai_agent_tasks_created", table_name="ai_agent_tasks")
    op.drop_index("ix_ai_agent_tasks_owner_status", table_name="ai_agent_tasks")
    op.drop_table("ai_agent_tasks")
    op.drop_table("ai_agent_definitions")
