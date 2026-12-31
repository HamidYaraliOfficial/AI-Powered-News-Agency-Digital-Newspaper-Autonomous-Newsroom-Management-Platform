"""Add explicit AI emergency kill-switch latch and cooperative task stop markers."""

from alembic import op
import sqlalchemy as sa


revision = "0029_ai_emergency_kill_switch"
down_revision = "0028_media_rights"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_gateway_policies",
        sa.Column("emergency_kill_switch", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("ai_gateway_policies", sa.Column("emergency_kill_reason", sa.Text(), nullable=True))
    op.add_column("ai_gateway_policies", sa.Column("emergency_kill_triggered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ai_gateway_policies", sa.Column("emergency_kill_triggered_by_user_id", sa.String(length=36), nullable=True))
    op.add_column("ai_gateway_policies", sa.Column("emergency_kill_recovered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ai_gateway_policies", sa.Column("emergency_kill_recovered_by_user_id", sa.String(length=36), nullable=True))
    with op.batch_alter_table("ai_gateway_policies") as batch:
        batch.create_foreign_key(
            "fk_ai_gateway_kill_triggered_by",
            "users",
            ["emergency_kill_triggered_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_ai_gateway_kill_recovered_by",
            "users",
            ["emergency_kill_recovered_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.add_column("ai_agent_tasks", sa.Column("stop_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ai_agent_tasks", sa.Column("stop_reason", sa.String(length=500), nullable=True))
    op.create_index("ix_ai_agent_tasks_stop_requested", "ai_agent_tasks", ["status", "stop_requested_at"])


def downgrade() -> None:
    op.drop_index("ix_ai_agent_tasks_stop_requested", table_name="ai_agent_tasks")
    op.drop_column("ai_agent_tasks", "stop_reason")
    op.drop_column("ai_agent_tasks", "stop_requested_at")
    with op.batch_alter_table("ai_gateway_policies") as batch:
        batch.drop_constraint("fk_ai_gateway_kill_recovered_by", type_="foreignkey")
        batch.drop_constraint("fk_ai_gateway_kill_triggered_by", type_="foreignkey")
    op.drop_column("ai_gateway_policies", "emergency_kill_recovered_by_user_id")
    op.drop_column("ai_gateway_policies", "emergency_kill_recovered_at")
    op.drop_column("ai_gateway_policies", "emergency_kill_triggered_by_user_id")
    op.drop_column("ai_gateway_policies", "emergency_kill_triggered_at")
    op.drop_column("ai_gateway_policies", "emergency_kill_reason")
    op.drop_column("ai_gateway_policies", "emergency_kill_switch")
