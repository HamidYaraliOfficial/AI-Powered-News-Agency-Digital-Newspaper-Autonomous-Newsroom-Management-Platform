"""Bind source attributions to an exact article version."""

from alembic import op
import sqlalchemy as sa


revision = "0009_version_bound_sources"
down_revision = "0008_fact_legal_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_sources",
        sa.Column("version_number", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE news_sources
            SET version_number = (
                SELECT news_articles.current_version_number
                FROM news_articles
                WHERE news_articles.id = news_sources.article_id
            )
            """
        )
    )
    with op.batch_alter_table("news_sources") as batch_op:
        batch_op.alter_column(
            "version_number",
            existing_type=sa.Integer(),
            nullable=False,
        )
        batch_op.create_foreign_key(
            "fk_news_sources_article_version",
            "news_versions",
            ["article_id", "version_number"],
            ["article_id", "version_number"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            "ix_news_sources_article_version",
            ["article_id", "version_number"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("news_sources") as batch_op:
        batch_op.drop_index("ix_news_sources_article_version")
        batch_op.drop_constraint("fk_news_sources_article_version", type_="foreignkey")
        batch_op.drop_column("version_number")
