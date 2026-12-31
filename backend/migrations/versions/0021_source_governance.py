"""Add confidential source lifecycle and independent source review records."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0021_source_governance"
down_revision = "0020_merge_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_sources",
        sa.Column(
            "confidentiality_level",
            sa.String(length=16),
            nullable=False,
            server_default="public",
        ),
    )
    op.add_column(
        "news_sources",
        sa.Column(
            "lifecycle_status",
            sa.String(length=16),
            nullable=False,
            server_default="active",
        ),
    )
    with op.batch_alter_table("news_sources") as batch_op:
        batch_op.create_check_constraint(
            "ck_news_source_confidentiality",
            "confidentiality_level IN ('public', 'confidential', 'anonymous')",
        )
        batch_op.create_check_constraint(
            "ck_news_source_lifecycle",
            "lifecycle_status IN ('active', 'disputed', 'unavailable', 'archived', 'superseded')",
        )
        batch_op.alter_column(
            "confidentiality_level",
            existing_type=sa.String(length=16),
            server_default=None,
        )
        batch_op.alter_column(
            "lifecycle_status",
            existing_type=sa.String(length=16),
            server_default=None,
        )

    op.create_table(
        "news_source_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("reviewer_user_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("review_method", sa.String(length=40), nullable=False),
        sa.Column("evidence_note", sa.Text(), nullable=False),
        sa.Column("evidence_digest", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "decision IN ('verified', 'disputed', 'needs_more_evidence', 'unavailable')",
            name="ck_news_source_review_decision",
        ),
        sa.CheckConstraint(
            "review_method IN ('primary_document', 'official_record', 'direct_contact', 'cross_source_corroboration', 'archived_copy', 'other')",
            name="ck_news_source_review_method",
        ),
        sa.ForeignKeyConstraint(["source_id"], ["news_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_source_reviews_source_id", "news_source_reviews", ["source_id"])
    op.create_index("ix_news_source_reviews_article_id", "news_source_reviews", ["article_id"])
    op.create_index("ix_news_source_reviews_reviewer_user_id", "news_source_reviews", ["reviewer_user_id"])
    op.create_index(
        "ix_news_source_reviews_source_created",
        "news_source_reviews",
        ["source_id", "created_at"],
    )
    op.create_index(
        "ix_news_source_reviews_article_version",
        "news_source_reviews",
        ["article_id", "version_number"],
    )

    connection = op.get_bind()
    permission_ids = {}
    for slug, action, description in (
        ("news.source.review", "source_review", "Independently review evidence and provenance for a source"),
        ("news.source.manage", "source_manage", "Manage source lifecycle and confidentiality classification"),
    ):
        permission_id = str(uuid4())
        permission_ids[slug] = permission_id
        connection.execute(
            sa.text(
                "INSERT INTO permissions (id, slug, resource, action, description) "
                "VALUES (:id, :slug, 'news', :action, :description)"
            ),
            {
                "id": permission_id,
                "slug": slug,
                "action": action,
                "description": description,
            },
        )

    review_roles = connection.execute(
        sa.text("SELECT id FROM roles WHERE slug IN ('fact_checker', 'editor_in_chief', 'super_admin')")
    ).fetchall()
    manage_roles = connection.execute(
        sa.text("SELECT id FROM roles WHERE slug IN ('section_editor', 'editor_in_chief', 'super_admin')")
    ).fetchall()

    for role in review_roles:
        connection.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id, created_at) "
                "VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"
            ),
            {"role_id": role.id, "permission_id": permission_ids["news.source.review"]},
        )
    for role in manage_roles:
        connection.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id, created_at) "
                "VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"
            ),
            {"role_id": role.id, "permission_id": permission_ids["news.source.manage"]},
        )


def downgrade() -> None:
    op.drop_index("ix_news_source_reviews_article_version", table_name="news_source_reviews")
    op.drop_index("ix_news_source_reviews_source_created", table_name="news_source_reviews")
    op.drop_index("ix_news_source_reviews_reviewer_user_id", table_name="news_source_reviews")
    op.drop_index("ix_news_source_reviews_article_id", table_name="news_source_reviews")
    op.drop_index("ix_news_source_reviews_source_id", table_name="news_source_reviews")
    op.drop_table("news_source_reviews")

    connection = op.get_bind()
    permission_ids = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug IN ('news.source.review', 'news.source.manage')")
    ).fetchall()
    for permission in permission_ids:
        connection.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission.id},
        )
        connection.execute(
            sa.text("DELETE FROM permissions WHERE id = :permission_id"),
            {"permission_id": permission.id},
        )

    with op.batch_alter_table("news_sources") as batch_op:
        batch_op.drop_constraint("ck_news_source_confidentiality", type_="check")
        batch_op.drop_constraint("ck_news_source_lifecycle", type_="check")
        batch_op.drop_column("lifecycle_status")
        batch_op.drop_column("confidentiality_level")
