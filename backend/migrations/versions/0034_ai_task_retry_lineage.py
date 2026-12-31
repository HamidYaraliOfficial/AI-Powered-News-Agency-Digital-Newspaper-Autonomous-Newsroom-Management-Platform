"""Add bounded retry lineage for standalone AI agent tasks."""

from alembic import op
import sqlalchemy as sa


revision = "0034_ai_task_retry_lineage"
down_revision = "0033_ai_workflow_orchestration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_agent_tasks") as batch:
        batch.add_column(sa.Column("retry_of_task_id", sa.String(length=36), nullable=True))
        batch.create_foreign_key(
            "fk_ai_agent_tasks_retry_of_task",
            "ai_agent_tasks",
            ["retry_of_task_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(
            "ix_ai_agent_tasks_retry_of_task_id",
            ["retry_of_task_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("ai_agent_tasks") as batch:
        batch.drop_index("ix_ai_agent_tasks_retry_of_task_id")
        batch.drop_constraint("fk_ai_agent_tasks_retry_of_task", type_="foreignkey")
        batch.drop_column("retry_of_task_id")
