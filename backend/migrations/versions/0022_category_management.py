"""Add hierarchical newsroom categories and seed the Persian category catalogue."""

from datetime import datetime, timezone
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0022_category_management"
down_revision = "0021_source_governance"
branch_labels = None
depends_on = None


DEFAULT_CATEGORIES = (
    ("سیاسی", "politics", "اخبار و گزارش‌های سیاسی"),
    ("اقتصادی", "economy", "اخبار و تحلیل‌های اقتصادی"),
    ("اجتماعی", "society", "رویدادها و مسائل اجتماعی"),
    ("بین‌الملل", "world", "اخبار و تحولات بین‌المللی"),
    ("فرهنگ و هنر", "culture-arts", "فرهنگ، هنر و ادبیات"),
    ("ورزش", "sports", "اخبار و رویدادهای ورزشی"),
    ("فناوری", "technology", "علم و صنعت فناوری"),
    ("علم و دانش", "science", "پژوهش، علم و دانش"),
    ("سلامت", "health", "سلامت و پزشکی"),
    ("آموزش", "education", "آموزش و نظام آموزشی"),
    ("محیط زیست", "environment", "محیط زیست و اقلیم"),
    ("حوادث", "incidents", "حوادث و رویدادهای عمومی"),
    ("اقتصاد دیجیتال", "digital-economy", "اقتصاد دیجیتال و کسب‌وکارهای آنلاین"),
    ("رسانه", "media", "رسانه و صنعت ارتباطات"),
    ("استان‌ها و مناطق", "regions", "استان‌ها و مناطق"),
    ("گزارش ویژه", "special-report", "گزارش‌های ویژه و پرونده‌های عمیق"),
    ("یادداشت و تحلیل", "opinion-analysis", "یادداشت، دیدگاه و تحلیل"),
    ("مصاحبه", "interviews", "مصاحبه‌ها و گفت‌وگوها"),
    ("چندرسانه‌ای", "multimedia", "محتوای تصویری، صوتی و ویدئویی"),
)


def upgrade() -> None:
    with op.batch_alter_table("news_categories") as batch:
        batch.add_column(sa.Column("parent_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("image_url", sa.String(length=2048), nullable=True))
        batch.add_column(sa.Column("responsible_user_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("seo_title", sa.String(length=180), nullable=True))
        batch.add_column(sa.Column("seo_description", sa.String(length=320), nullable=True))
        batch.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            )
        )
        batch.create_foreign_key(
            "fk_news_categories_parent_id",
            "news_categories",
            ["parent_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_news_categories_responsible_user_id",
            "users",
            ["responsible_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.alter_column(
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            server_default=None,
        )

    op.create_index("ix_news_categories_parent_id", "news_categories", ["parent_id"])
    op.create_index("ix_news_categories_responsible_user_id", "news_categories", ["responsible_user_id"])

    connection = op.get_bind()
    existing_slugs = {
        row[0] for row in connection.execute(sa.text("SELECT slug FROM news_categories")).fetchall()
    }
    now = datetime.now(timezone.utc)
    category_table = sa.table(
        "news_categories",
        sa.column("id", sa.String(36)),
        sa.column("name", sa.String(120)),
        sa.column("slug", sa.String(160)),
        sa.column("description", sa.String(500)),
        sa.column("display_order", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    seed_rows = [
        {
            "id": str(uuid4()),
            "name": name,
            "slug": slug,
            "description": description,
            "display_order": order * 10,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        for order, (name, slug, description) in enumerate(DEFAULT_CATEGORIES)
        if slug not in existing_slugs
    ]
    if seed_rows:
        connection.execute(category_table.insert(), seed_rows)

    permission = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug = 'news.category.manage'")
    ).first()
    if permission is None:
        permission_id = str(uuid4())
        connection.execute(
            sa.text(
                "INSERT INTO permissions (id, slug, resource, action, description) "
                "VALUES (:id, 'news.category.manage', 'news', 'category_manage', :description)"
            ),
            {
                "id": permission_id,
                "description": "Create, update, order and deactivate newsroom categories",
            },
        )
        role_rows = connection.execute(
            sa.text("SELECT id FROM roles WHERE slug IN ('editor_in_chief', 'super_admin')")
        ).fetchall()
        for role in role_rows:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id, created_at) "
                    "VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"
                ),
                {"role_id": role.id, "permission_id": permission_id},
            )


def downgrade() -> None:
    connection = op.get_bind()
    permission = connection.execute(
        sa.text("SELECT id FROM permissions WHERE slug = 'news.category.manage'")
    ).first()
    if permission is not None:
        connection.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission.id},
        )
        connection.execute(
            sa.text("DELETE FROM permissions WHERE id = :permission_id"),
            {"permission_id": permission.id},
        )

    op.drop_index("ix_news_categories_responsible_user_id", table_name="news_categories")
    op.drop_index("ix_news_categories_parent_id", table_name="news_categories")
    with op.batch_alter_table("news_categories") as batch:
        batch.drop_constraint("fk_news_categories_responsible_user_id", type_="foreignkey")
        batch.drop_constraint("fk_news_categories_parent_id", type_="foreignkey")
        batch.drop_column("updated_at")
        batch.drop_column("seo_description")
        batch.drop_column("seo_title")
        batch.drop_column("responsible_user_id")
        batch.drop_column("image_url")
        batch.drop_column("parent_id")
