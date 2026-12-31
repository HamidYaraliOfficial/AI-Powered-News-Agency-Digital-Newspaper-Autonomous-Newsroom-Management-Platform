"""Merge newsletter and notification schema branches."""

from alembic import op


revision = "0020_merge_heads"
down_revision = ("0019_newsletter_encrypt_email", "0018_user_notifications")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both parent branches contain independent additive tables.
    # This revision intentionally joins their histories without changing data.
    pass


def downgrade() -> None:
    # Alembic will downgrade both parent branches after this merge revision.
    pass
