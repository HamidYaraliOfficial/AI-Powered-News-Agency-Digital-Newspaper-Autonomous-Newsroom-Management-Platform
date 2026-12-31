"""Add editorial task assignments and a dedicated assignment permission."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0017_editorial_assign"
down_revision = "0016_saved_news"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_assignments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("assigned_to_user_id", sa.String(length=36), nullable=False),
        sa.Column("assigned_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("assignment_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "assignment_type IN ('reporting', 'editing', 'copy_edit', 'fact_check', 'legal_review', 'publication')",
            name="ck_news_assignment_type",
        ),
        sa.CheckConstraint(
            "status IN ('assigned', 'accepted', 'in_progress', 'blocked', 'completed', 'cancelled')",
            name="ck_news_assignment_status",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_news_assignment_priority",
        ),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_assignments_article_id", "news_assignments", ["article_id"])
    op.create_index("ix_news_assignments_assigned_to_user_id", "news_assignments", ["assigned_to_user_id"])
    op.create_index("ix_news_assignments_assigned_by_user_id", "news_assignments", ["assigned_by_user_id"])
    op.create_index(
        "ix_news_assignments_assignee_status_due",
        "news_assignments",
        ["assigned_to_user_id", "status", "due_at"],
    )
    op.create_index(
        "ix_news_assignments_article_status",
        "news_assignments",
        ["article_id", "status"],
    )

    op.create_table(
        "news_assignment_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("assignment_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=True),
        sa.Column("to_status", sa.String(length=24), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["news_assignments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_assignment_events_assignment_id", "news_assignment_events", ["assignment_id"])
    op.create_index(
        "ix_news_assignment_events_assignment_created",
        "news_assignment_events",
        ["assignment_id", "created_at"],
    )

    connection = op.get_bind()
    permission_id = str(uuid4())
    connection.execute(
        sa.text(
            "INSERT INTO permissions (id, slug, resource, action, description) "
            "VALUES (:id, 'news.assign', 'news', 'assign', 'Assign newsroom tasks to qualified staff')"
        ),
        {"id": permission_id},
    )
    role_rows = connection.execute(
        sa.text("SELECT id, slug FROM roles WHERE slug IN ('section_editor', 'editor_in_chief', 'super_admin')")
    ).fetchall()
    for role in role_rows:
        connection.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id, created_at) "
                "VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"
            ),
            {"role_id": role.id, "permission_id": permission_id},
        )


def downgrade() -> None:
    op.drop_index("ix_news_assignment_events_assignment_created", table_name="news_assignment_events")
    op.drop_index("ix_news_assignment_events_assignment_id", table_name="news_assignment_events")
    op.drop_table("news_assignment_events")
    op.drop_index("ix_news_assignments_article_status", table_name="news_assignments")
    op.drop_index("ix_news_assignments_assignee_status_due", table_name="news_assignments")
    op.drop_index("ix_news_assignments_assigned_by_user_id", table_name="news_assignments")
    op.drop_index("ix_news_assignments_assigned_to_user_id", table_name="news_assignments")
    op.drop_index("ix_news_assignments_article_id", table_name="news_assignments")
    op.drop_table("news_assignments")
    connection = op.get_bind()
    permission_id = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug = 'news.assign'")
    ).scalar()
    if permission_id is not None:
        connection.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("DELETE FROM permissions WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
