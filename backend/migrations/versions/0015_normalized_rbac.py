"""Add normalized RBAC roles, permissions and user assignments."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0015_normalized_rbac"
down_revision = "0014_news_lifecycle_published_event"
branch_labels = None
depends_on = None


ROLE_DEFINITIONS = [
    ("reader", "Reader", "Public reader account"),
    ("reporter", "Reporter", "Creates and submits news drafts"),
    ("section_editor", "Section editor", "Reviews editorial submissions"),
    ("editor_in_chief", "Editor in chief", "Controls publication and risk classification"),
    ("super_admin", "Super administrator", "Administrative control"),
    ("fact_checker", "Fact checker", "Independent claim and evidence review"),
    ("legal_reviewer", "Legal reviewer", "Independent legal risk review"),
]

PERMISSION_DEFINITIONS = [
    ("news.read", "news", "read", "Read public and authorized newsroom stories"),
    ("news.create", "news", "create", "Create newsroom drafts"),
    ("news.edit_own", "news", "edit_own", "Edit own draft versions"),
    ("news.edit_any", "news", "edit_any", "Edit newsroom draft versions"),
    ("news.submit", "news", "submit", "Submit drafts to review"),
    ("news.review", "news", "review", "Record editorial decisions"),
    ("news.publish", "news", "publish", "Publish approved versions"),
    ("news.schedule", "news", "schedule", "Schedule and cancel publication"),
    ("news.unpublish", "news", "unpublish", "Remove published content from public routes"),
    ("news.retract", "news", "retract", "Retract public stories"),
    ("news.correct", "news", "correct", "Start correction versions"),
    ("news.risk_assess", "news", "risk_assess", "Set article risk classification"),
    ("news.fact_check", "news", "fact_check", "Record independent fact-check evidence"),
    ("news.legal_review", "news", "legal_review", "Record independent legal review"),
    ("tips.submit", "tips", "submit", "Submit public news tips"),
    ("tips.queue", "tips", "queue", "Review the public news tip queue"),
    ("tips.view_private", "tips", "view_private", "View encrypted private tip details"),
    ("tips.manage", "tips", "manage", "Update tip workflow state"),
    ("ai.use", "ai", "use", "Create and execute supervised AI tasks"),
    ("ai.manage", "ai", "manage", "Manage AI providers models and policy"),
    ("users.roles.manage", "users", "roles_manage", "Assign and revoke user roles"),
    ("audit.read", "audit", "read", "Read audit events"),
    ("categories.manage", "categories", "manage", "Manage newsroom categories"),
]

ROLE_PERMISSIONS = {
    "reader": ["news.read", "tips.submit"],
    "reporter": [
        "news.read", "news.create", "news.edit_own", "news.submit",
        "tips.submit", "ai.use",
    ],
    "section_editor": [
        "news.read", "news.create", "news.edit_own", "news.submit", "news.review",
        "tips.queue", "tips.manage", "ai.use",
    ],
    "fact_checker": ["news.read", "news.fact_check", "ai.use"],
    "legal_reviewer": ["news.read", "news.legal_review"],
    "editor_in_chief": [
        "news.read", "news.create", "news.edit_own", "news.edit_any", "news.submit",
        "news.review", "news.publish", "news.schedule", "news.unpublish", "news.retract",
        "news.correct", "news.risk_assess", "news.fact_check", "news.legal_review",
        "tips.queue", "tips.manage", "ai.use",
    ],
    "super_admin": [item[0] for item in PERMISSION_DEFINITIONS],
}


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_roles_slug", "roles", ["slug"], unique=True)

    op.create_table(
        "permissions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("resource", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_permissions_slug", "permissions", ["slug"], unique=True)

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.String(length=36), nullable=False),
        sa.Column("permission_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )
    op.create_index("ix_role_permissions_role_permission", "role_permissions", ["role_id", "permission_id"], unique=True)

    op.create_table(
        "user_roles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("role_id", sa.String(length=36), nullable=False),
        sa.Column("granted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
    )
    op.create_index("ix_user_roles_user_active", "user_roles", ["user_id", "revoked_at", "expires_at"], unique=False)

    connection = op.get_bind()
    role_ids: dict[str, str] = {}
    for slug, display_name, description in ROLE_DEFINITIONS:
        role_id = str(uuid4())
        role_ids[slug] = role_id
        connection.execute(
            sa.text(
                "INSERT INTO roles (id, slug, display_name, description, is_system, is_active, created_at) "
                "VALUES (:id, :slug, :name, :description, :is_system, :is_active, CURRENT_TIMESTAMP)"
            ),
            {
                "id": role_id,
                "slug": slug,
                "name": display_name,
                "description": description,
                "is_system": True,
                "is_active": True,
            },
        )

    permission_ids: dict[str, str] = {}
    for slug, resource, action, description in PERMISSION_DEFINITIONS:
        permission_id = str(uuid4())
        permission_ids[slug] = permission_id
        connection.execute(
            sa.text(
                "INSERT INTO permissions (id, slug, resource, action, description) "
                "VALUES (:id, :slug, :resource, :action, :description)"
            ),
            {
                "id": permission_id,
                "slug": slug,
                "resource": resource,
                "action": action,
                "description": description,
            },
        )

    for role_slug, permission_slugs in ROLE_PERMISSIONS.items():
        for permission_slug in permission_slugs:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id, created_at) "
                    "VALUES (:role_id, :permission_id, CURRENT_TIMESTAMP)"
                ),
                {
                    "role_id": role_ids[role_slug],
                    "permission_id": permission_ids[permission_slug],
                },
            )

    # Backfill existing single-role accounts into normalized role assignments.
    users = connection.execute(sa.text("SELECT id, role FROM users")).fetchall()
    for user in users:
        role_id = role_ids.get(user.role, role_ids["reader"])
        connection.execute(
            sa.text(
                "INSERT INTO user_roles (id, user_id, role_id, created_at) "
                "VALUES (:id, :user_id, :role_id, CURRENT_TIMESTAMP)"
            ),
            {"id": str(uuid4()), "user_id": user.id, "role_id": role_id},
        )


def downgrade() -> None:
    op.drop_index("ix_user_roles_user_active", table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_index("ix_role_permissions_role_permission", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_index("ix_permissions_slug", table_name="permissions")
    op.drop_table("permissions")
    op.drop_index("ix_roles_slug", table_name="roles")
    op.drop_table("roles")
