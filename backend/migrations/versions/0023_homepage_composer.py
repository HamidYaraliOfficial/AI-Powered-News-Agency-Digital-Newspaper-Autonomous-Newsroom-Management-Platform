"""Add database-driven homepage sections and theme settings."""

from datetime import datetime, timezone
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0023_homepage_composer"
down_revision = "0022_category_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "homepage_settings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("theme", sa.String(length=32), nullable=False),
        sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "homepage_sections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("section_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("section_type", sa.String(length=16), nullable=False),
        sa.Column("category_id", sa.String(length=36), nullable=True),
        sa.Column("selected_article_ids", sa.JSON(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("story_limit", sa.Integer(), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("theme", sa.String(length=16), nullable=False),
        sa.Column("breaking_priority", sa.String(length=16), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("section_type IN ('lead', 'breaking', 'featured', 'latest', 'category', 'custom')", name="ck_homepage_section_type"),
        sa.CheckConstraint("theme IN ('editorial', 'compact', 'image-led')", name="ck_homepage_section_theme"),
        sa.CheckConstraint("breaking_priority IN ('normal', 'important', 'urgent', 'critical')", name="ck_homepage_section_breaking_priority"),
        sa.CheckConstraint("story_limit >= 1 AND story_limit <= 30", name="ck_homepage_section_story_limit"),
        sa.ForeignKeyConstraint(["category_id"], ["news_categories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("section_key", name="uq_homepage_section_key"),
    )
    op.create_index("ix_homepage_sections_category_id", "homepage_sections", ["category_id"])
    op.create_index("ix_homepage_sections_visible_order", "homepage_sections", ["is_visible", "display_order"])

    now = datetime.now(timezone.utc)
    connection = op.get_bind()
    connection.execute(
        sa.text("INSERT INTO homepage_settings (id, theme, updated_at) VALUES ('default', 'editorial', :updated_at)"),
        {"updated_at": now},
    )
    section_table = sa.table(
        "homepage_sections",
        sa.column("id", sa.String(36)), sa.column("section_key", sa.String(80)),
        sa.column("title", sa.String(160)), sa.column("section_type", sa.String(16)),
        sa.column("category_id", sa.String(36)), sa.column("selected_article_ids", sa.JSON()),
        sa.column("display_order", sa.Integer()), sa.column("story_limit", sa.Integer()),
        sa.column("is_visible", sa.Boolean()), sa.column("starts_at", sa.DateTime(timezone=True)),
        sa.column("ends_at", sa.DateTime(timezone=True)), sa.column("theme", sa.String(16)),
        sa.column("breaking_priority", sa.String(16)), sa.column("created_by_user_id", sa.String(36)),
        sa.column("updated_by_user_id", sa.String(36)), sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    seeds = [
        ("breaking-news", "خبر فوری", "breaking", 0, 5, False, "urgent"),
        ("lead-story", "خبر اصلی", "lead", 10, 1, True, "normal"),
        ("featured-stories", "اخبار منتخب", "featured", 20, 4, True, "normal"),
        ("latest-news", "جدیدترین اخبار", "latest", 30, 8, True, "normal"),
    ]
    connection.execute(
        section_table.insert(),
        [
            {
                "id": str(uuid4()), "section_key": key, "title": title,
                "section_type": section_type, "category_id": None, "selected_article_ids": [],
                "display_order": order, "story_limit": limit, "is_visible": visible,
                "starts_at": None, "ends_at": None, "theme": "editorial",
                "breaking_priority": priority, "created_by_user_id": None,
                "updated_by_user_id": None, "created_at": now, "updated_at": now,
            }
            for key, title, section_type, order, limit, visible, priority in seeds
        ],
    )

    permission_id = str(uuid4())
    connection.execute(
        sa.text(
            "INSERT INTO permissions (id, slug, resource, action, description) "
            "VALUES (:id, 'homepage.layout.manage', 'homepage', 'layout_manage', :description)"
        ),
        {"id": permission_id, "description": "Manage public homepage layout, sections, timing and theme"},
    )
    for role in connection.execute(
        sa.text("SELECT id FROM roles WHERE slug IN ('editor_in_chief', 'super_admin')")
    ).fetchall():
        connection.execute(
            sa.text("INSERT INTO role_permissions (role_id, permission_id, created_at) VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"),
            {"role_id": role.id, "permission_id": permission_id},
        )


def downgrade() -> None:
    connection = op.get_bind()
    permission = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug = 'homepage.layout.manage'")
    ).first()
    if permission is not None:
        connection.execute(sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission.id})
        connection.execute(sa.text("DELETE FROM permissions WHERE id = :permission_id"), {"permission_id": permission.id})
    op.drop_index("ix_homepage_sections_visible_order", table_name="homepage_sections")
    op.drop_index("ix_homepage_sections_category_id", table_name="homepage_sections")
    op.drop_table("homepage_sections")
    op.drop_table("homepage_settings")
