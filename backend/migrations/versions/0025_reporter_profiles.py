"""Create public journalist profile records, separate from private user accounts."""

from alembic import op
import sqlalchemy as sa


revision = "0025_reporter_profiles"
down_revision = "0024_news_search_facets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reporter_profiles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("display_name", sa.String(length=180), nullable=False),
        sa.Column("job_title", sa.String(length=120), nullable=True),
        sa.Column("expertise", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("biography", sa.Text(), nullable=True),
        sa.Column("image_url", sa.String(length=2048), nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_reporter_profiles_user_id"),
        sa.UniqueConstraint("slug", name="uq_reporter_profiles_slug"),
    )
    op.create_index("ix_reporter_profiles_public_slug", "reporter_profiles", ["is_public", "slug"])
    with op.batch_alter_table("reporter_profiles") as batch:
        batch.alter_column("expertise", existing_type=sa.JSON(), server_default=None)
        batch.alter_column("is_public", existing_type=sa.Boolean(), server_default=None)
        batch.alter_column("created_at", existing_type=sa.DateTime(timezone=True), server_default=None)
        batch.alter_column("updated_at", existing_type=sa.DateTime(timezone=True), server_default=None)


def downgrade() -> None:
    op.drop_index("ix_reporter_profiles_public_slug", table_name="reporter_profiles")
    op.drop_table("reporter_profiles")
