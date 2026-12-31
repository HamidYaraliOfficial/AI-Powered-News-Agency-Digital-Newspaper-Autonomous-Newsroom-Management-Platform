"""Add stop-request provenance to AI agent tasks."""

from alembic import op
import sqlalchemy as sa


revision = "0035_ai_task_stop_source"
down_revision = "0034_ai_task_retry_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_agent_tasks") as batch:
        batch.add_column(sa.Column("stop_source", sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ai_agent_tasks") as batch:
        batch.drop_column("stop_source")
