"""Add reader correction/complaint intake, event history and the feedback.manage permission."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0027_reader_feedback"
down_revision = "0026_breaking_news"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reader_feedback",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tracking_digest", sa.String(length=64), nullable=False),
        sa.Column("feedback_type", sa.String(length=16), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=True),
        sa.Column("title_ciphertext", sa.Text(), nullable=False),
        sa.Column("message_ciphertext", sa.Text(), nullable=False),
        sa.Column("contact_email_ciphertext", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="received"),
        sa.Column("assigned_to_user_id", sa.String(length=36), nullable=True),
        sa.Column("public_resolution", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("feedback_type IN ('correction', 'complaint')", name="ck_reader_feedback_type"),
        sa.CheckConstraint("status IN ('received', 'triaged', 'in_review', 'resolved', 'rejected')", name="ck_reader_feedback_status"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tracking_digest", name="uq_reader_feedback_tracking_digest"),
    )
    op.create_index("ix_reader_feedback_status_created", "reader_feedback", ["status", "created_at"])
    op.create_index("ix_reader_feedback_assignee_status", "reader_feedback", ["assigned_to_user_id", "status"])
    op.create_index("ix_reader_feedback_article", "reader_feedback", ["article_id"])

    op.create_table(
        "reader_feedback_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("feedback_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=True),
        sa.Column("to_status", sa.String(length=24), nullable=True),
        sa.Column("public_message", sa.Text(), nullable=True),
        sa.Column("internal_note_ciphertext", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("event_type IN ('received', 'status_changed', 'assigned', 'updated')", name="ck_reader_feedback_event_type"),
        sa.ForeignKeyConstraint(["feedback_id"], ["reader_feedback.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reader_feedback_events_feedback_created", "reader_feedback_events", ["feedback_id", "created_at"])

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ('assignment_created', 'assignment_status_changed', 'assignment_cancelled', 'feedback_assigned')",
        )

    connection = op.get_bind()
    permission_id = str(uuid4())
    connection.execute(
        sa.text(
            "INSERT INTO permissions (id, slug, resource, action, description) "
            "VALUES (:id, :slug, :resource, :action, :description)"
        ),
        {
            "id": permission_id,
            "slug": "feedback.manage",
            "resource": "feedback",
            "action": "manage",
            "description": "Review, assign and resolve reader corrections and complaints",
        },
    )
    role_rows = connection.execute(
        sa.text("SELECT id, slug FROM roles WHERE slug IN ('section_editor', 'editor_in_chief', 'super_admin') AND is_active = TRUE")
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
    connection = op.get_bind()
    permission = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug = 'feedback.manage'")
    ).first()
    if permission is not None:
        connection.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission.id},
        )
        connection.execute(
            sa.text("DELETE FROM permissions WHERE id = :permission_id"),
            {"permission_id": permission.id},
        )

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ('assignment_created', 'assignment_status_changed', 'assignment_cancelled')",
        )

    op.drop_index("ix_reader_feedback_events_feedback_created", table_name="reader_feedback_events")
    op.drop_table("reader_feedback_events")
    op.drop_index("ix_reader_feedback_article", table_name="reader_feedback")
    op.drop_index("ix_reader_feedback_assignee_status", table_name="reader_feedback")
    op.drop_index("ix_reader_feedback_status_created", table_name="reader_feedback")
    op.drop_table("reader_feedback")
