"""Add confidential public news tips and tracking digest."""

from alembic import op
import sqlalchemy as sa


revision = "0003_news_tips"
down_revision = "0002_newsroom_cms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_tips",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tracking_digest", sa.String(length=64), nullable=False),
        sa.Column("reporter_name_ciphertext", sa.Text(), nullable=True),
        sa.Column("contact_email_ciphertext", sa.Text(), nullable=True),
        sa.Column("title_ciphertext", sa.Text(), nullable=False),
        sa.Column("description_ciphertext", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("event_location_ciphertext", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confidentiality", sa.Boolean(), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("public_note", sa.String(length=1000), nullable=True),
        sa.Column("internal_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('received', 'initial_review', 'assigned', 'under_investigation', "
            "'more_information_required', 'accepted', 'rejected', 'closed')",
            name="ck_news_tip_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tracking_digest"),
    )
    op.create_index("ix_news_tips_status", "news_tips", ["status"], unique=False)
    op.create_index(
        "ix_news_tips_tracking_digest",
        "news_tips",
        ["tracking_digest"],
        unique=True,
    )
    op.create_index(
        "ix_news_tips_status_created",
        "news_tips",
        ["status", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_news_tips_status_created", table_name="news_tips")
    op.drop_index("ix_news_tips_tracking_digest", table_name="news_tips")
    op.drop_index("ix_news_tips_status", table_name="news_tips")
    op.drop_table("news_tips")
