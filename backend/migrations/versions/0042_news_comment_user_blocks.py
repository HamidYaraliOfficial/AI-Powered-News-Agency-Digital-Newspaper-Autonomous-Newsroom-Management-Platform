"""Add audited comment-only user posting suspensions."""

from alembic import op
import sqlalchemy as sa


revision = "0042_news_comment_user_blocks"
down_revision = "0041_news_comments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_comment_user_blocks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("blocked_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("reason", sa.String(length=1200), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lifted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("lift_reason", sa.String(length=1200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "lifted_at IS NULL OR lift_reason IS NOT NULL",
            name="ck_news_comment_user_blocks_lift_reason",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocked_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lifted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_news_comment_user_blocks_user_created",
        "news_comment_user_blocks",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_news_comment_user_blocks_active_expiry",
        "news_comment_user_blocks",
        ["user_id", "lifted_at", "expires_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_news_comment_user_blocks_active_expiry",
        table_name="news_comment_user_blocks",
    )
    op.drop_index(
        "ix_news_comment_user_blocks_user_created",
        table_name="news_comment_user_blocks",
    )
    op.drop_table("news_comment_user_blocks")
