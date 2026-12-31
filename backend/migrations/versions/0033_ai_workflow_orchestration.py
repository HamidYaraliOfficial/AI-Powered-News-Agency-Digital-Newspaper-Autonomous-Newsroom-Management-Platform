"""Add AI workflow DAG definitions, idempotent runs and node tracking."""

from alembic import op
import sqlalchemy as sa


revision = "0033_ai_workflow_orchestration"
down_revision = "0032_ai_task_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_workflow_definitions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("display_name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("nodes", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("slug", name="uq_ai_agent_workflow_definition_slug"),
    )
    op.create_index(
        "ix_ai_agent_workflow_definitions_enabled_updated",
        "ai_agent_workflow_definitions",
        ["enabled", "updated_at"],
    )
    op.create_table(
        "ai_agent_workflow_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workflow_id", sa.String(length=36), nullable=False),
        sa.Column("workflow_slug", sa.String(length=80), nullable=False),
        sa.Column("workflow_name", sa.String(length=180), nullable=False),
        sa.Column("nodes_snapshot", sa.JSON(), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("input_ciphertext", sa.Text(), nullable=False),
        sa.Column("input_digest", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued','running','awaiting_approval','needs_revision','completed','failed','cancelled')",
            name="ck_ai_workflow_run_status",
        ),
        sa.ForeignKeyConstraint(["workflow_id"], ["ai_agent_workflow_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("requested_by_user_id", "idempotency_key", name="uq_ai_workflow_run_request_key"),
    )
    op.create_index("ix_ai_workflow_runs_status_created", "ai_agent_workflow_runs", ["status", "created_at"])
    op.create_index("ix_ai_workflow_runs_owner_created", "ai_agent_workflow_runs", ["requested_by_user_id", "created_at"])
    op.create_table(
        "ai_agent_workflow_node_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workflow_run_id", sa.String(length=36), nullable=False),
        sa.Column("node_key", sa.String(length=40), nullable=False),
        sa.Column("agent_slug", sa.String(length=80), nullable=False),
        sa.Column("task_type", sa.String(length=40), nullable=False),
        sa.Column("depends_on", sa.JSON(), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("task_id", sa.String(length=36), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending','queued','awaiting_approval','completed','revision_requested','failed','skipped')",
            name="ck_ai_workflow_node_run_status",
        ),
        sa.ForeignKeyConstraint(["workflow_run_id"], ["ai_agent_workflow_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["ai_agent_tasks.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("workflow_run_id", "node_key", name="uq_ai_workflow_node_run_key"),
        sa.UniqueConstraint("task_id", name="uq_ai_workflow_node_run_task"),
    )
    op.create_index("ix_ai_workflow_node_runs_status_updated", "ai_agent_workflow_node_runs", ["status", "updated_at"])


def downgrade() -> None:
    op.drop_index("ix_ai_workflow_node_runs_status_updated", table_name="ai_agent_workflow_node_runs")
    op.drop_table("ai_agent_workflow_node_runs")
    op.drop_index("ix_ai_workflow_runs_owner_created", table_name="ai_agent_workflow_runs")
    op.drop_index("ix_ai_workflow_runs_status_created", table_name="ai_agent_workflow_runs")
    op.drop_table("ai_agent_workflow_runs")
    op.drop_index("ix_ai_agent_workflow_definitions_enabled_updated", table_name="ai_agent_workflow_definitions")
    op.drop_table("ai_agent_workflow_definitions")
