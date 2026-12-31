"""Add bounded, malware-scanned media upload metadata."""

from alembic import op
import sqlalchemy as sa


revision = "0031_media_uploads"
down_revision = "0030_merge_ai_messaging_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "media_assets",
        sa.Column("upload_source", sa.String(length=16), nullable=False, server_default="external"),
    )
    op.add_column("media_assets", sa.Column("storage_key", sa.String(length=255), nullable=True))
    op.add_column("media_assets", sa.Column("original_filename", sa.String(length=255), nullable=True))
    op.add_column("media_assets", sa.Column("detected_mime_type", sa.String(length=100), nullable=True))
    op.add_column("media_assets", sa.Column("sha256_digest", sa.String(length=64), nullable=True))
    op.add_column("media_assets", sa.Column("file_size_bytes", sa.BigInteger(), nullable=True))
    op.add_column(
        "media_assets",
        sa.Column("scan_status", sa.String(length=20), nullable=False, server_default="not_applicable"),
    )
    op.add_column("media_assets", sa.Column("scan_engine", sa.String(length=80), nullable=True))
    op.add_column("media_assets", sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_media_assets_sha256_digest", "media_assets", ["sha256_digest"])
    op.create_index("ix_media_assets_scan_source", "media_assets", ["scan_status", "upload_source"])
    op.create_index("uq_media_assets_storage_key", "media_assets", ["storage_key"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_media_assets_storage_key", table_name="media_assets")
    op.drop_index("ix_media_assets_scan_source", table_name="media_assets")
    op.drop_index("ix_media_assets_sha256_digest", table_name="media_assets")
    op.drop_column("media_assets", "scanned_at")
    op.drop_column("media_assets", "scan_engine")
    op.drop_column("media_assets", "scan_status")
    op.drop_column("media_assets", "file_size_bytes")
    op.drop_column("media_assets", "sha256_digest")
    op.drop_column("media_assets", "detected_mime_type")
    op.drop_column("media_assets", "original_filename")
    op.drop_column("media_assets", "storage_key")
    op.drop_column("media_assets", "upload_source")
