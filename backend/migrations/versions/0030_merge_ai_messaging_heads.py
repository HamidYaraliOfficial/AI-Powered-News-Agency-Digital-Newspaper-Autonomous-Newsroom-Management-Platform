"""Merge the emergency-stop and messaging/newsletter migration branches."""

from alembic import op


revision = "0030_merge_ai_messaging_heads"
down_revision = ("0029_ai_emergency_kill_switch", "0029_messaging_campaigns")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both parent migrations are independent additions. The merge revision
    # intentionally performs no schema operation.
    pass


def downgrade() -> None:
    # Alembic will downgrade through both parent branches.
    pass
