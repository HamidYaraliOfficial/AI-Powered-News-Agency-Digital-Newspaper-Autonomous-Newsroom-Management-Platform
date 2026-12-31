"""Add AI provider registry, model catalog, policy and usage ledger."""

from alembic import op
import sqlalchemy as sa


revision = "0010_ai_gateway_registry"
down_revision = "0009_version_bound_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_providers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("provider_type", sa.String(length=32), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("credential_ciphertext", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "provider_type IN ('openai_compatible', 'anthropic', 'gemini', 'ollama')",
            name="ck_ai_provider_type",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_ai_provider_slug"),
    )
    op.create_table(
        "ai_models",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("model_key", sa.String(length=200), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("max_context_tokens", sa.Integer(), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("supported_tasks", sa.JSON(), nullable=False),
        sa.Column("billing_tier", sa.String(length=16), nullable=False),
        sa.Column("license_name", sa.String(length=200), nullable=True),
        sa.Column("commercial_use_allowed", sa.Boolean(), nullable=True),
        sa.Column("input_cost_per_million", sa.Numeric(12, 6), nullable=True),
        sa.Column("output_cost_per_million", sa.Numeric(12, 6), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "billing_tier IN ('free', 'paid', 'unknown')",
            name="ck_ai_model_billing_tier",
        ),
        sa.CheckConstraint("max_context_tokens > 0", name="ck_ai_model_context_tokens"),
        sa.CheckConstraint(
            "input_cost_per_million IS NULL OR input_cost_per_million >= 0",
            name="ck_ai_model_input_cost",
        ),
        sa.CheckConstraint(
            "output_cost_per_million IS NULL OR output_cost_per_million >= 0",
            name="ck_ai_model_output_cost",
        ),
        sa.ForeignKeyConstraint(["provider_id"], ["ai_providers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "model_key", name="uq_ai_model_provider_key"),
    )
    op.create_index("ix_ai_models_provider_enabled", "ai_models", ["provider_id", "enabled"], unique=False)

    op.create_table(
        "ai_gateway_policies",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("ai_enabled", sa.Boolean(), nullable=False),
        sa.Column("autonomy_level", sa.Integer(), nullable=False),
        sa.Column("allow_paid_models", sa.Boolean(), nullable=False),
        sa.Column("daily_request_limit", sa.Integer(), nullable=False),
        sa.Column("daily_token_limit", sa.Integer(), nullable=False),
        sa.Column("monthly_budget_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("default_model_id", sa.String(length=36), nullable=True),
        sa.Column("fallback_model_id", sa.String(length=36), nullable=True),
        sa.Column("task_routes", sa.JSON(), nullable=False),
        sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("autonomy_level BETWEEN 0 AND 5", name="ck_ai_policy_autonomy"),
        sa.CheckConstraint("daily_request_limit > 0", name="ck_ai_policy_daily_requests"),
        sa.CheckConstraint("daily_token_limit > 0", name="ck_ai_policy_daily_tokens"),
        sa.CheckConstraint("max_output_tokens BETWEEN 1 AND 32768", name="ck_ai_policy_output_tokens"),
        sa.CheckConstraint("monthly_budget_usd IS NULL OR monthly_budget_usd >= 0", name="ck_ai_policy_monthly_budget"),
        sa.ForeignKeyConstraint(["default_model_id"], ["ai_models.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["fallback_model_id"], ["ai_models.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "ai_usage_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("request_id", sa.String(length=100), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("provider_id", sa.String(length=36), nullable=True),
        sa.Column("model_id", sa.String(length=36), nullable=True),
        sa.Column("task_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="ck_ai_usage_tokens"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["model_id"], ["ai_models.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["provider_id"], ["ai_providers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_usage_records_request_id", "ai_usage_records", ["request_id"], unique=False)
    op.create_index("ix_ai_usage_created_status", "ai_usage_records", ["created_at", "status"], unique=False)
    op.create_index("ix_ai_usage_task_created", "ai_usage_records", ["task_type", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ai_usage_task_created", table_name="ai_usage_records")
    op.drop_index("ix_ai_usage_created_status", table_name="ai_usage_records")
    op.drop_index("ix_ai_usage_records_request_id", table_name="ai_usage_records")
    op.drop_table("ai_usage_records")
    op.drop_table("ai_gateway_policies")
    op.drop_index("ix_ai_models_provider_enabled", table_name="ai_models")
    op.drop_table("ai_models")
    op.drop_table("ai_providers")
