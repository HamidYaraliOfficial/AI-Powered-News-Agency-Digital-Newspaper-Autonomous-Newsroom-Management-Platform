from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, NewsCategory, User


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, factory


def create_admin(client, factory):
    email = "category-admin@example.com"
    password = "a-very-long-category-admin-password"
    registered = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = "super_admin"
        db.commit()
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_category_management_supports_hierarchy_seo_and_owner_metadata():
    client, engine, factory = setup_client()
    try:
        admin = create_admin(client, factory)
        parent = client.post(
            "/api/news/categories",
            headers=admin,
            json={
                "name": "فناوری",
                "slug": "technology-parent",
                "description": "دسته مادر فناوری",
                "image_url": "https://cdn.example.com/categories/technology.png",
                "seo_title": "اخبار فناوری",
                "seo_description": "آخرین اخبار و تحلیل‌های فناوری",
            },
        )
        assert parent.status_code == 201, parent.text
        parent_data = parent.json()
        assert parent_data["image_url"].startswith("https://")
        assert parent_data["seo_title"] == "اخبار فناوری"

        child = client.post(
            "/api/news/categories",
            headers=admin,
            json={
                "name": "هوش مصنوعی",
                "slug": "artificial-intelligence",
                "parent_id": parent_data["id"],
                "description": "هوش مصنوعی و یادگیری ماشین",
            },
        )
        assert child.status_code == 201, child.text
        assert child.json()["parent_id"] == parent_data["id"]

        public = client.get("/api/news/categories")
        assert public.status_code == 200
        assert any(item["slug"] == "artificial-intelligence" for item in public.json())

        managed = client.get("/api/news/categories/manage", headers=admin)
        assert managed.status_code == 200
        assert len(managed.json()) == 2

        cycle = client.patch(
            f"/api/news/categories/{parent_data['id']}",
            headers=admin,
            json={"parent_id": child.json()["id"]},
        )
        assert cycle.status_code == 409, cycle.text

        parent_deactivate = client.delete(
            f"/api/news/categories/{parent_data['id']}",
            headers=admin,
        )
        assert parent_deactivate.status_code == 409

        child_deactivate = client.delete(
            f"/api/news/categories/{child.json()['id']}",
            headers=admin,
        )
        assert child_deactivate.status_code == 200
        assert child_deactivate.json()["is_active"] is False
        remaining_public = client.get("/api/news/categories").json()
        assert all(item["slug"] != "artificial-intelligence" for item in remaining_public)

        reactivated = client.patch(
            f"/api/news/categories/{child.json()['id']}",
            headers=admin,
            json={"is_active": True},
        )
        assert reactivated.status_code == 200, reactivated.text
        assert reactivated.json()["is_active"] is True
        reactivated_public = client.get("/api/news/categories").json()
        assert any(item["slug"] == "artificial-intelligence" for item in reactivated_public)

        parent_blocked_again = client.delete(
            f"/api/news/categories/{parent_data['id']}",
            headers=admin,
        )
        assert parent_blocked_again.status_code == 409

        final_deactivation = client.delete(
            f"/api/news/categories/{child.json()['id']}",
            headers=admin,
        )
        assert final_deactivation.status_code == 200
        final_public = client.get("/api/news/categories").json()
        assert all(item["slug"] != "artificial-intelligence" for item in final_public)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_category_writes_require_editor_in_chief_or_super_admin():
    client, engine, factory = setup_client()
    try:
        registered = client.post(
            "/api/auth/register",
            json={"email": "category-reader@example.com", "password": "a-very-long-reader-password"},
        )
        assert registered.status_code == 201
        login = client.post(
            "/api/auth/login",
            json={"email": "category-reader@example.com", "password": "a-very-long-reader-password"},
        )
        assert login.status_code == 200
        reader = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = client.post(
            "/api/news/categories",
            headers=reader,
            json={"name": "فناوری", "slug": "reader-category"},
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_category_owner_must_be_an_active_editor_or_newsroom_admin():
    client, engine, factory = setup_client()
    try:
        admin = create_admin(client, factory)

        reporter_email = "category-reporter@example.com"
        reporter_password = "a-very-long-category-reporter-password"
        assert client.post(
            "/api/auth/register",
            json={"email": reporter_email, "password": reporter_password},
        ).status_code == 201
        with factory() as db:
            reporter = db.scalar(select(User).where(User.email == reporter_email))
            assert reporter is not None
            reporter.role = "reporter"
            db.commit()
            reporter_id = reporter.id

        rejected = client.post(
            "/api/news/categories",
            headers=admin,
            json={
                "name": "گزارشگری",
                "slug": "category-reporter-owner",
                "responsible_user_id": reporter_id,
            },
        )
        assert rejected.status_code == 422, rejected.text

        editor_email = "category-editor@example.com"
        assert client.post(
            "/api/auth/register",
            json={"email": editor_email, "password": "a-very-long-category-editor-password"},
        ).status_code == 201
        with factory() as db:
            editor = db.scalar(select(User).where(User.email == editor_email))
            assert editor is not None
            editor.role = "section_editor"
            db.commit()
            editor_id = editor.id

        search = client.get(
            "/api/news/categories/staff",
            headers=admin,
            params={"query": "category-editor"},
        )
        assert search.status_code == 200, search.text
        assert any(candidate["id"] == editor_id for candidate in search.json())

        accepted = client.post(
            "/api/news/categories",
            headers=admin,
            json={
                "name": "سرویس سردبیری",
                "slug": "category-section-owner",
                "responsible_user_id": editor_id,
            },
        )
        assert accepted.status_code == 201, accepted.text
        assert accepted.json()["responsible_user_id"] == editor_id
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
