"""Add version-bound fact-check and legal review gates."""

from alembic import op
import sqlalchemy as sa


revision = "0008_fact_legal_review"
down_revision = "0007_mfa_totp_replay_guard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_articles",
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="routine"),
    )
    op.add_column(
        "news_articles",
        sa.Column("risk_assessment_note", sa.Text(), nullable=True),
    )
    with op.batch_alter_table("news_articles") as batch_op:
        batch_op.create_check_constraint(
            "ck_news_article_risk_level",
            "risk_level IN ('routine', 'sensitive', 'high')",
        )
    op.create_table(
        "news_fact_checks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("reviewer_user_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("evidence_items", sa.JSON(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "decision IN ('verified', 'revision_required', 'disputed')",
            name="ck_news_fact_check_decision",
        ),
        sa.ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_fact_checks_article_id", "news_fact_checks", ["article_id"], unique=False)
    op.create_index("ix_news_fact_checks_reviewer_user_id", "news_fact_checks", ["reviewer_user_id"], unique=False)
    op.create_index("ix_news_fact_checks_article_version", "news_fact_checks", ["article_id", "version_number"], unique=False)
    op.create_index("ix_news_fact_checks_reviewer_created", "news_fact_checks", ["reviewer_user_id", "created_at"], unique=False)

    op.create_table(
        "news_legal_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("reviewer_user_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("areas_reviewed", sa.JSON(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "decision IN ('cleared', 'revision_required', 'hold')",
            name="ck_news_legal_review_decision",
        ),
        sa.ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_legal_reviews_article_id", "news_legal_reviews", ["article_id"], unique=False)
    op.create_index("ix_news_legal_reviews_reviewer_user_id", "news_legal_reviews", ["reviewer_user_id"], unique=False)
    op.create_index("ix_news_legal_reviews_article_version", "news_legal_reviews", ["article_id", "version_number"], unique=False)
    op.create_index("ix_news_legal_reviews_reviewer_created", "news_legal_reviews", ["reviewer_user_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_news_legal_reviews_reviewer_created", table_name="news_legal_reviews")
    op.drop_index("ix_news_legal_reviews_article_version", table_name="news_legal_reviews")
    op.drop_index("ix_news_legal_reviews_reviewer_user_id", table_name="news_legal_reviews")
    op.drop_index("ix_news_legal_reviews_article_id", table_name="news_legal_reviews")
    op.drop_table("news_legal_reviews")
    op.drop_index("ix_news_fact_checks_reviewer_created", table_name="news_fact_checks")
    op.drop_index("ix_news_fact_checks_article_version", table_name="news_fact_checks")
    op.drop_index("ix_news_fact_checks_reviewer_user_id", table_name="news_fact_checks")
    op.drop_index("ix_news_fact_checks_article_id", table_name="news_fact_checks")
    op.drop_table("news_fact_checks")
    with op.batch_alter_table("news_articles") as batch_op:
        batch_op.drop_constraint("ck_news_article_risk_level", type_="check")
        batch_op.drop_column("risk_assessment_note")
        batch_op.drop_column("risk_level")
