"""Add per-user saved public news stories."""

from alembic import op
import sqlalchemy as sa


revision = "0016_saved_news"
down_revision = "0015_normalized_rbac"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_saved_articles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "article_id", name="uq_user_saved_article"),
    )
    op.create_index(
        "ix_user_saved_articles_user_saved",
        "user_saved_articles",
        ["user_id", "saved_at"],
        unique=False,
    )
    op.create_index(
        "ix_user_saved_articles_article",
        "user_saved_articles",
        ["article_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_user_saved_articles_article", table_name="user_saved_articles")
    op.drop_index("ix_user_saved_articles_user_saved", table_name="user_saved_articles")
    op.drop_table("user_saved_articles")
