"""Add immutable human review decisions for completed AI task outputs."""

from alembic import op
import sqlalchemy as sa


revision = "0032_ai_task_reviews"
down_revision = "0031_media_uploads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_task_reviews",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer_user_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=False),
        sa.Column("output_digest", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint(
            "decision IN ('approved', 'revision_requested', 'rejected')",
            name="ck_ai_agent_task_review_decision",
        ),
        sa.ForeignKeyConstraint(["task_id"], ["ai_agent_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("task_id"),
    )
    op.create_index(
        "ix_ai_agent_task_reviews_reviewer_created",
        "ai_agent_task_reviews",
        ["reviewer_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_agent_task_reviews_reviewer_created", table_name="ai_agent_task_reviews")
    op.drop_table("ai_agent_task_reviews")
