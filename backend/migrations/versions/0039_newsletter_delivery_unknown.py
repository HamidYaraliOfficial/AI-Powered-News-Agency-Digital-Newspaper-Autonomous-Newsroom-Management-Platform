"""Represent ambiguous newsletter SMTP outcomes without blind retries."""

from alembic import op


revision = "0039_newsletter_delivery_unknown"
down_revision = "0038_performance_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("newsletter_campaign_deliveries") as batch:
        batch.drop_constraint("ck_newsletter_campaign_delivery_status", type_="check")
        batch.create_check_constraint(
            "ck_newsletter_campaign_delivery_status",
            "status IN ('pending', 'sending', 'sent', 'failed', 'delivery_unknown')",
        )

    with op.batch_alter_table("newsletter_campaigns") as batch:
        batch.drop_constraint("ck_newsletter_campaign_status", type_="check")
        batch.create_check_constraint(
            "ck_newsletter_campaign_status",
            "status IN ('draft', 'scheduled', 'sending', 'sent', 'failed', 'needs_review', 'cancelled')",
        )


def downgrade() -> None:
    with op.batch_alter_table("newsletter_campaigns") as batch:
        batch.drop_constraint("ck_newsletter_campaign_status", type_="check")
        batch.create_check_constraint(
            "ck_newsletter_campaign_status",
            "status IN ('draft', 'scheduled', 'sending', 'sent', 'failed', 'cancelled')",
        )

    with op.batch_alter_table("newsletter_campaign_deliveries") as batch:
        batch.drop_constraint("ck_newsletter_campaign_delivery_status", type_="check")
        batch.create_check_constraint(
            "ck_newsletter_campaign_delivery_status",
            "status IN ('pending', 'sending', 'sent', 'failed')",
        )
