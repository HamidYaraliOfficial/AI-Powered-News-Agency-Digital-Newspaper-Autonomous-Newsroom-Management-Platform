"""Add per-agent model assignments and independent budget ceilings."""

from alembic import op
import sqlalchemy as sa


revision = "0037_ai_agent_model_budgets"
down_revision = "0036_breaking_news_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_agent_definitions") as batch:
        batch.add_column(sa.Column("assigned_model_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("daily_request_limit", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("daily_token_limit", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("monthly_budget_usd", sa.Numeric(12, 6), nullable=True))
        batch.create_foreign_key(
            "fk_ai_agent_definitions_assigned_model",
            "ai_models",
            ["assigned_model_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_check_constraint(
            "ck_ai_agent_daily_request_limit",
            "daily_request_limit IS NULL OR daily_request_limit > 0",
        )
        batch.create_check_constraint(
            "ck_ai_agent_daily_token_limit",
            "daily_token_limit IS NULL OR daily_token_limit > 0",
        )
        batch.create_check_constraint(
            "ck_ai_agent_monthly_budget",
            "monthly_budget_usd IS NULL OR monthly_budget_usd >= 0",
        )

    with op.batch_alter_table("ai_agent_tasks") as batch:
        batch.add_column(sa.Column("selected_model_id", sa.String(length=36), nullable=True))
        batch.create_foreign_key(
            "fk_ai_agent_tasks_selected_model",
            "ai_models",
            ["selected_model_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(
            "ix_ai_agent_tasks_selected_model_id",
            ["selected_model_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("ai_agent_tasks") as batch:
        batch.drop_index("ix_ai_agent_tasks_selected_model_id")
        batch.drop_constraint("fk_ai_agent_tasks_selected_model", type_="foreignkey")
        batch.drop_column("selected_model_id")

    with op.batch_alter_table("ai_agent_definitions") as batch:
        batch.drop_constraint("ck_ai_agent_monthly_budget", type_="check")
        batch.drop_constraint("ck_ai_agent_daily_token_limit", type_="check")
        batch.drop_constraint("ck_ai_agent_daily_request_limit", type_="check")
        batch.drop_constraint("fk_ai_agent_definitions_assigned_model", type_="foreignkey")
        batch.drop_column("monthly_budget_usd")
        batch.drop_column("daily_token_limit")
        batch.drop_column("daily_request_limit")
        batch.drop_column("assigned_model_id")
