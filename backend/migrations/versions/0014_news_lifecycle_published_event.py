"""Allow ordinary publication as a lifecycle timeline event."""

from alembic import op


revision = "0014_news_lifecycle_published_event"
down_revision = "0013_news_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("news_lifecycle_events") as batch_op:
        batch_op.drop_constraint("ck_news_lifecycle_event_type", type_="check")
        batch_op.create_check_constraint(
            "ck_news_lifecycle_event_type",
            "event_type IN ('published', 'scheduled', 'scheduled_publish', 'schedule_cancelled', 'schedule_blocked', 'unpublished', 'correction_started', 'correction_published', 'retracted')",
        )


def downgrade() -> None:
    with op.batch_alter_table("news_lifecycle_events") as batch_op:
        batch_op.drop_constraint("ck_news_lifecycle_event_type", type_="check")
        batch_op.create_check_constraint(
            "ck_news_lifecycle_event_type",
            "event_type IN ('scheduled', 'scheduled_publish', 'schedule_cancelled', 'schedule_blocked', 'unpublished', 'correction_started', 'correction_published', 'retracted')",
        )
