"""Version-bound media rights and review permissions."""
from uuid import uuid4
from alembic import op
import sqlalchemy as sa

revision = "0028_media_rights"
down_revision = "0027_reader_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "media_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("media_type", sa.String(24), nullable=False),
        sa.Column("storage_url", sa.String(2048), nullable=False),
        sa.Column("origin_url", sa.String(2048)),
        sa.Column("creator_name", sa.String(180), nullable=False),
        sa.Column("rights_holder", sa.String(180), nullable=False),
        sa.Column("license_code", sa.String(40), nullable=False, server_default="unknown"),
        sa.Column("license_url", sa.String(2048)),
        sa.Column("permitted_uses", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("publication_restrictions", sa.Text()),
        sa.Column("required_attribution", sa.String(1000)),
        sa.Column("evidence_url", sa.String(2048)),
        sa.Column("rights_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("rights_expires_at", sa.DateTime(timezone=True)),
        sa.Column("rights_verified_at", sa.DateTime(timezone=True)),
        sa.Column("rights_review_note", sa.Text()),
        sa.Column("reviewed_by_user_id", sa.String(36)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_user_id", sa.String(36)),
        sa.Column("updated_by_user_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("media_type IN ('image','video','audio','document','illustration','infographic','other')", name="ck_media_asset_type"),
        sa.CheckConstraint("license_code IN ('public_domain','cc0','cc_by_4_0','cc_by_sa_4_0','cc_by_nc_4_0','cc_by_nd_4_0','cc_by_nc_sa_4_0','editorial_permission','direct_permission','all_rights_reserved','custom','unknown')", name="ck_media_asset_license"),
        sa.CheckConstraint("rights_status IN ('pending','cleared','restricted','disputed','rejected')", name="ck_media_asset_rights_status"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_media_assets_rights_active_updated", "media_assets", ["rights_status", "is_active", "updated_at"])

    op.create_table(
        "news_media_attachments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("asset_id", sa.String(36), nullable=False),
        sa.Column("article_id", sa.String(36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("usage_context", sa.String(24), nullable=False, server_default="web"),
        sa.Column("alt_text", sa.String(500)),
        sa.Column("caption", sa.Text()),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attached_by_user_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("usage_context IN ('web','print','social','newsletter','broadcast','archive','internal')", name="ck_news_media_attachment_usage"),
        sa.CheckConstraint("display_order >= 0 AND display_order <= 10000", name="ck_news_media_attachment_order"),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["article_id", "version_number"], ["news_versions.article_id", "news_versions.version_number"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["attached_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("asset_id", "article_id", "version_number", name="uq_news_media_attachment_asset_version"),
    )
    op.create_index("ix_news_media_attachments_article_version", "news_media_attachments", ["article_id", "version_number", "display_order"])

    op.create_table(
        "media_rights_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("asset_id", sa.String(36), nullable=False),
        sa.Column("actor_user_id", sa.String(36)),
        sa.Column("event_type", sa.String(24), nullable=False),
        sa.Column("from_status", sa.String(24)),
        sa.Column("to_status", sa.String(24)),
        sa.Column("note", sa.Text()),
        sa.Column("changed_fields", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("event_type IN ('created','metadata_updated','rights_reviewed','attached','detached','deactivated')", name="ck_media_rights_event_type"),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_media_rights_events_asset_created", "media_rights_events", ["asset_id", "created_at"])

    connection = op.get_bind()
    perms = {}
    for slug, action, description in [
        ("media.read", "read", "View media assets and rights records"),
        ("media.manage", "manage", "Create media assets and attach them to news versions"),
        ("media.review", "review", "Clear, restrict, dispute or reject media rights"),
    ]:
        pid = str(uuid4())
        perms[slug] = pid
        connection.execute(sa.text(
            "INSERT INTO permissions (id, slug, resource, action, description) VALUES (:id,:slug,'media',:action,:description)"
        ), {"id": pid, "slug": slug, "action": action, "description": description})
    grants = {
        "section_editor": ("media.read", "media.manage"),
        "editor_in_chief": ("media.read", "media.manage", "media.review"),
        "legal_reviewer": ("media.read", "media.review"),
        "super_admin": ("media.read", "media.manage", "media.review"),
    }
    for role_slug, scopes in grants.items():
        role = connection.execute(sa.text(
            "SELECT id FROM roles WHERE slug=:slug AND is_active=TRUE"
        ), {"slug": role_slug}).first()
        if role:
            for scope in scopes:
                connection.execute(sa.text(
                    "INSERT INTO role_permissions (role_id,permission_id,created_at) VALUES (:role,:permission,CURRENT_TIMESTAMP)"
                ), {"role": role.id, "permission": perms[scope]})


def downgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(sa.text(
        "SELECT id FROM permissions WHERE slug IN ('media.read','media.manage','media.review')"
    )).fetchall()
    for row in rows:
        connection.execute(sa.text("DELETE FROM role_permissions WHERE permission_id=:pid"), {"pid": row.id})
        connection.execute(sa.text("DELETE FROM permissions WHERE id=:pid"), {"pid": row.id})
    op.drop_index("ix_media_rights_events_asset_created", table_name="media_rights_events")
    op.drop_table("media_rights_events")
    op.drop_index("ix_news_media_attachments_article_version", table_name="news_media_attachments")
    op.drop_table("news_media_attachments")
    op.drop_index("ix_media_assets_rights_active_updated", table_name="media_assets")
    op.drop_table("media_assets")
