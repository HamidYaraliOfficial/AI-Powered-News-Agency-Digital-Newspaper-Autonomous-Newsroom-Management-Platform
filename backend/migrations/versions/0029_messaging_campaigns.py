"""Add staff messaging, notification preferences and queued newsletter campaigns."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0029_messaging_campaigns"
down_revision = "0028_media_rights"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("newsletter_subscriptions", sa.Column("unsubscribe_token_ciphertext", sa.Text(), nullable=True))
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.String(length=36), primary_key=True),
        sa.Column("assignment_notifications", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("feedback_notifications", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("message_notifications", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "staff_message_threads",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("thread_type", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("article_id", sa.String(length=36)),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("thread_type IN ('direct', 'story')", name="ck_staff_message_thread_type"),
        sa.CheckConstraint("(thread_type = 'direct' AND article_id IS NULL) OR (thread_type = 'story' AND article_id IS NOT NULL)", name="ck_staff_message_thread_article"),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_staff_message_threads_updated", "staff_message_threads", ["updated_at"])

    op.create_table(
        "staff_message_thread_members",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("thread_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("last_read_at", sa.DateTime(timezone=True)),
        sa.Column("muted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["thread_id"], ["staff_message_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("thread_id", "user_id", name="uq_staff_message_thread_member"),
    )
    op.create_index("ix_staff_message_thread_members_user", "staff_message_thread_members", ["user_id", "thread_id"])

    op.create_table(
        "staff_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("thread_id", sa.String(length=36), nullable=False),
        sa.Column("sender_user_id", sa.String(length=36), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("length(body) > 0 AND length(body) <= 5000", name="ck_staff_message_body_length"),
        sa.ForeignKeyConstraint(["thread_id"], ["staff_message_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_staff_messages_thread_created", "staff_messages", ["thread_id", "created_at", "id"])

    op.create_table(
        "newsletter_campaigns",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("subject", sa.String(length=240), nullable=False),
        sa.Column("introduction", sa.Text(), nullable=False),
        sa.Column("campaign_type", sa.String(length=24), nullable=False),
        sa.Column("cadence", sa.String(length=12), nullable=False, server_default="once"),
        sa.Column("article_slugs", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("next_run_at", sa.DateTime(timezone=True)),
        sa.Column("last_enqueued_at", sa.DateTime(timezone=True)),
        sa.Column("last_sent_at", sa.DateTime(timezone=True)),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("updated_by_user_id", sa.String(length=36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("campaign_type IN ('daily_digest', 'selected_stories', 'custom')", name="ck_newsletter_campaign_type"),
        sa.CheckConstraint("cadence IN ('once', 'daily')", name="ck_newsletter_campaign_cadence"),
        sa.CheckConstraint("status IN ('draft', 'scheduled', 'sending', 'sent', 'failed', 'cancelled')", name="ck_newsletter_campaign_status"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_newsletter_campaigns_due", "newsletter_campaigns", ["status", "next_run_at"])

    op.create_table(
        "newsletter_campaign_deliveries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("campaign_id", sa.String(length=36), nullable=False),
        sa.Column("subscription_id", sa.String(length=36), nullable=False),
        sa.Column("period_key", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_code", sa.String(length=80)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("status IN ('pending', 'sending', 'sent', 'failed')", name="ck_newsletter_campaign_delivery_status"),
        sa.ForeignKeyConstraint(["campaign_id"], ["newsletter_campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["newsletter_subscriptions.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("campaign_id", "subscription_id", "period_key", name="uq_newsletter_campaign_delivery_period"),
    )
    op.create_index("ix_newsletter_campaign_deliveries_due", "newsletter_campaign_deliveries", ["status", "next_attempt_at", "lease_until"])

    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ('assignment_created', 'assignment_status_changed', 'assignment_cancelled', 'feedback_assigned', 'staff_message_received')",
        )

    connection = op.get_bind()
    permission_ids = {}
    definitions = [
        ("staff_messages.use", "staff_messages", "use", "Create and access staff conversations in which the user is a member"),
        ("newsletter.manage", "newsletter", "manage", "Create, schedule and cancel newsletter campaigns"),
    ]
    for slug, resource, action, description in definitions:
        permission_id = str(uuid4())
        permission_ids[slug] = permission_id
        connection.execute(
            sa.text("INSERT INTO permissions (id, slug, resource, action, description) VALUES (:id,:slug,:resource,:action,:description)"),
            {"id": permission_id, "slug": slug, "resource": resource, "action": action, "description": description},
        )

    grants = {
        "reporter": ("staff_messages.use",),
        "section_editor": ("staff_messages.use",),
        "editor_in_chief": ("staff_messages.use", "newsletter.manage"),
        "super_admin": ("staff_messages.use", "newsletter.manage"),
        "fact_checker": ("staff_messages.use",),
        "legal_reviewer": ("staff_messages.use",),
    }
    for role_slug, scopes in grants.items():
        role = connection.execute(
            sa.text("SELECT id FROM roles WHERE slug=:slug AND is_active=TRUE"),
            {"slug": role_slug},
        ).first()
        if role:
            for scope in scopes:
                connection.execute(
                    sa.text("INSERT INTO role_permissions (role_id,permission_id,created_at) VALUES (:role,:permission,CURRENT_TIMESTAMP)"),
                    {"role": role.id, "permission": permission_ids[scope]},
                )


def downgrade() -> None:
    op.drop_column("newsletter_subscriptions", "unsubscribe_token_ciphertext")
    connection = op.get_bind()
    for permission in connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug IN ('staff_messages.use','newsletter.manage')")
    ).fetchall():
        connection.execute(sa.text("DELETE FROM role_permissions WHERE permission_id=:pid"), {"pid": permission.id})
        connection.execute(sa.text("DELETE FROM permissions WHERE id=:pid"), {"pid": permission.id})
    with op.batch_alter_table("user_notifications") as batch:
        batch.drop_constraint("ck_user_notification_type", type_="check")
        batch.create_check_constraint(
            "ck_user_notification_type",
            "notification_type IN ('assignment_created', 'assignment_status_changed', 'assignment_cancelled', 'feedback_assigned')",
        )
    op.drop_index("ix_newsletter_campaign_deliveries_due", table_name="newsletter_campaign_deliveries")
    op.drop_table("newsletter_campaign_deliveries")
    op.drop_index("ix_newsletter_campaigns_due", table_name="newsletter_campaigns")
    op.drop_table("newsletter_campaigns")
    op.drop_index("ix_staff_messages_thread_created", table_name="staff_messages")
    op.drop_table("staff_messages")
    op.drop_index("ix_staff_message_thread_members_user", table_name="staff_message_thread_members")
    op.drop_table("staff_message_thread_members")
    op.drop_index("ix_staff_message_threads_updated", table_name="staff_message_threads")
    op.drop_table("staff_message_threads")
    op.drop_table("notification_preferences")
