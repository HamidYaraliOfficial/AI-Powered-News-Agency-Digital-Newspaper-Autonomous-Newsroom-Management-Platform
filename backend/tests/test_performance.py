from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import (
    AIAgentDefinition,
    AIAgentTask,
    AIUsageRecord,
    EditorialPerformanceSnapshot,
    Base,
    NewsArticle,
    NewsAssignment,
    NewsCategory,
    NewsLifecycleEvent,
    NewsVersion,
    ReporterProfile,
    User,
)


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


def create_user(client, factory, email, password, role):
    created = client.post("/api/auth/register", json={"email": email, "password": password})
    assert created.status_code == 201, created.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
        user_id = user.id
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}


def seed_performance_data(factory, editor_id, reporter_id):
    now = datetime.now(timezone.utc)
    with factory() as db:
        category = NewsCategory(
            name="Technology",
            slug="technology-performance",
            description="Performance fixture section",
            is_active=True,
        )
        db.add(category)
        db.flush()

        db.add(
            ReporterProfile(
                user_id=reporter_id,
                slug="reporter-performance-fixture",
                display_name="Reporter One",
                job_title="Technology Reporter",
                expertise=["technology"],
                biography="Performance fixture only.",
                is_public=False,
            )
        )
        article = NewsArticle(
            slug="performance-fixture-story",
            title="Performance fixture story",
            subtitle=None,
            summary="Summary for the performance endpoint test.",
            body="A sufficiently long article body for the performance endpoint integration test.",
            category_id=category.id,
            author_user_id=reporter_id,
            status="published",
            current_version_number=1,
            published_version_number=1,
            created_at=now - timedelta(days=2),
            updated_at=now - timedelta(days=1),
            published_at=now - timedelta(days=1),
            scheduled_publish_at=now - timedelta(days=2, hours=12),
        )
        db.add(article)
        db.flush()
        db.add(
            NewsVersion(
                article_id=article.id,
                version_number=1,
                title=article.title,
                subtitle=None,
                summary=article.summary,
                body=article.body,
                content_type="news",
                edit_note="Initial version",
                created_by_user_id=reporter_id,
                created_at=now - timedelta(days=2),
            )
        )
        db.add(
            NewsLifecycleEvent(
                article_id=article.id,
                version_number=1,
                event_type="correction_published",
                actor_user_id=editor_id,
                actor_type="user",
                note="Corrected a date in the story.",
                created_at=now - timedelta(hours=2),
            )
        )

        completed_assignment = NewsAssignment(
            article_id=article.id,
            assigned_to_user_id=reporter_id,
            assigned_by_user_id=editor_id,
            assignment_type="reporting",
            status="completed",
            priority="normal",
            due_at=now - timedelta(hours=2),
            created_at=now - timedelta(hours=18),
            updated_at=now - timedelta(hours=1),
            completed_at=now - timedelta(hours=1),
        )
        overdue_assignment = NewsAssignment(
            article_id=article.id,
            assigned_to_user_id=reporter_id,
            assigned_by_user_id=editor_id,
            assignment_type="editing",
            status="in_progress",
            priority="high",
            due_at=now - timedelta(hours=1),
            created_at=now - timedelta(days=1),
            updated_at=now,
            completed_at=None,
        )
        db.add_all([completed_assignment, overdue_assignment])

        agent = AIAgentDefinition(
            slug="reporter-assistant",
            display_name="Reporter Assistant",
            description="Fixture AI agent for metrics tests.",
            system_prompt_ciphertext="encrypted-test-prompt",
            supported_tasks=["draft"],
            allowed_roles=["reporter"],
            allowed_tools=[],
            enabled=True,
            prompt_version=1,
        )
        db.add(agent)
        db.flush()
        task = AIAgentTask(
            agent_id=agent.id,
            requested_by_user_id=reporter_id,
            task_type="draft",
            status="completed",
            input_ciphertext="encrypted-input",
            input_digest="a" * 64,
            output_ciphertext=None,
            output_digest=None,
            requires_human_review=True,
            autonomy_level=1,
            attempts=1,
            created_at=now - timedelta(hours=2),
            updated_at=now - timedelta(hours=1),
            completed_at=now - timedelta(hours=1),
        )
        db.add(task)
        db.flush()
        db.add(
            AIUsageRecord(
                request_id=task.correlation_id,
                actor_user_id=reporter_id,
                provider_id=None,
                model_id=None,
                task_type="draft",
                status="succeeded",
                input_tokens=100,
                output_tokens=200,
                estimated_cost_usd=0.002,
                latency_ms=1500,
                error_code=None,
                created_at=now - timedelta(hours=1),
            )
        )
        db.commit()


def test_editorial_performance_summary_aggregates_human_and_ai_metrics():
    client, engine, factory = setup_client()
    try:
        editor_id, editor_headers = create_user(
            client,
            factory,
            "performance-editor@example.com",
            "a-long-performance-editor-password",
            "editor_in_chief",
        )
        reporter_id, _ = create_user(
            client,
            factory,
            "performance-reporter@example.com",
            "a-long-performance-reporter-password",
            "reporter",
        )
        seed_performance_data(factory, editor_id, reporter_id)

        response = client.get("/api/performance/summary?days=30", headers=editor_headers)
        assert response.status_code == 200, response.text
        result = response.json()

        assert result["window_days"] == 30
        assert result["editorial"]["articles_created"] == 1
        assert result["editorial"]["articles_published"] == 1
        assert result["editorial"]["corrected_published_articles"] == 1
        assert result["editorial"]["correction_rate"] == 100.0
        assert result["editorial"]["versions_created"] == 1
        assert result["editorial"]["assignments_created"] == 2
        assert result["editorial"]["assignments_completed_in_window"] == 1
        assert result["editorial"]["assignments_overdue_now"] == 1
        assert result["reporters"][0]["display_name"] == "Reporter One"
        assert result["sections"][0]["category_name"] == "Technology"

        assert result["ai"]["tasks_total"] == 1
        assert result["ai"]["tasks_completed"] == 1
        assert result["ai"]["tasks_requiring_human_review"] == 1
        assert result["ai"]["provider_attempts"] == 1
        assert result["ai"]["input_tokens"] == 100
        assert result["ai"]["output_tokens"] == 200
        assert result["ai"]["estimated_cost_usd"] == 0.002
        assert result["ai"]["by_agent"][0]["agent_slug"] == "reporter-assistant"
        assert result["ai"]["by_task_type"][0]["task_type"] == "draft"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_editorial_performance_requires_editor_in_chief_or_super_admin():
    client, engine, factory = setup_client()
    try:
        _, reader_headers = create_user(
            client,
            factory,
            "performance-reader@example.com",
            "a-long-performance-reader-password",
            "reader",
        )
        forbidden = client.get("/api/performance/summary", headers=reader_headers)
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_editorial_performance_rejects_out_of_range_window():
    client, engine, factory = setup_client()
    try:
        editor_id, editor_headers = create_user(
            client,
            factory,
            "performance-window-editor@example.com",
            "a-long-performance-window-editor-password",
            "editor_in_chief",
        )
        assert editor_id
        response = client.get("/api/performance/summary?days=3", headers=editor_headers)
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_performance_snapshot_is_immutable_persisted_audited_and_integrity_checked():
    client, engine, factory = setup_client()
    try:
        editor_id, editor_headers = create_user(
            client,
            factory,
            "performance-snapshot-editor@example.com",
            "a-long-performance-snapshot-editor-password",
            "editor_in_chief",
        )
        reporter_id, _ = create_user(
            client,
            factory,
            "performance-snapshot-reporter@example.com",
            "a-long-performance-snapshot-reporter-password",
            "reporter",
        )
        seed_performance_data(factory, editor_id, reporter_id)

        created = client.post("/api/performance/snapshots?days=30", headers=editor_headers)
        assert created.status_code == 201, created.text
        snapshot = created.json()
        snapshot_id = snapshot["id"]
        assert snapshot["window_days"] == 30
        assert snapshot["created_by_user_id"] == editor_id
        assert snapshot["metrics"]["editorial"]["articles_published"] == 1
        assert len(snapshot["metrics_digest"]) == 64

        listed = client.get("/api/performance/snapshots?limit=10", headers=editor_headers)
        assert listed.status_code == 200, listed.text
        assert any(row["id"] == snapshot_id for row in listed.json())

        # Changing live newsroom state must not rewrite a previously saved report.
        with factory() as db:
            article = db.scalar(select(NewsArticle).where(NewsArticle.slug == "performance-fixture-story"))
            assert article is not None
            article.retracted_at = datetime.now(timezone.utc)
            db.commit()

        live = client.get("/api/performance/summary?days=30", headers=editor_headers)
        assert live.status_code == 200, live.text
        assert live.json()["editorial"]["articles_published"] == 0
        assert live.json()["editorial"]["published_articles_retracted"] == 1

        restored = client.get(f"/api/performance/snapshots/{snapshot_id}", headers=editor_headers)
        assert restored.status_code == 200, restored.text
        assert restored.json()["metrics"]["editorial"]["articles_published"] == 1
        assert restored.json()["metrics"]["editorial"]["published_articles_retracted"] == 0
        assert restored.json()["metrics_digest"] == snapshot["metrics_digest"]

        with factory() as db:
            stored = db.get(EditorialPerformanceSnapshot, snapshot_id)
            assert stored is not None
            assert stored.created_by_user_id == editor_id
            assert stored.metrics_digest == snapshot["metrics_digest"]
            tampered_json = dict(stored.metrics_json)
            tampered_editorial = dict(tampered_json["editorial"])
            tampered_editorial["articles_published"] = 999
            tampered_json["editorial"] = tampered_editorial
            stored.metrics_json = tampered_json
            db.commit()

        tampered = client.get(f"/api/performance/snapshots/{snapshot_id}", headers=editor_headers)
        assert tampered.status_code == 409
        assert "integrity" in tampered.json()["detail"].lower()

        reader_id, reader_headers = create_user(
            client,
            factory,
            "performance-snapshot-reader@example.com",
            "a-long-performance-snapshot-reader-password",
            "reader",
        )
        assert reader_id
        assert client.get("/api/performance/snapshots", headers=reader_headers).status_code == 403
        assert client.post("/api/performance/snapshots", headers=reader_headers).status_code == 403

    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_performance_snapshot_comparison_requires_same_window_and_returns_kpi_deltas():
    client, engine, factory = setup_client()
    try:
        editor_id, editor_headers = create_user(
            client,
            factory,
            "performance-compare-editor@example.com",
            "a-long-performance-compare-editor-password",
            "editor_in_chief",
        )
        reporter_id, _ = create_user(
            client,
            factory,
            "performance-compare-reporter@example.com",
            "a-long-performance-compare-reporter-password",
            "reporter",
        )
        seed_performance_data(factory, editor_id, reporter_id)

        baseline_response = client.post("/api/performance/snapshots?days=30", headers=editor_headers)
        assert baseline_response.status_code == 201, baseline_response.text
        baseline = baseline_response.json()

        with factory() as db:
            article = db.scalar(select(NewsArticle).where(NewsArticle.slug == "performance-fixture-story"))
            assert article is not None
            article.retracted_at = datetime.now(timezone.utc)
            db.commit()

        comparison_response = client.post("/api/performance/snapshots?days=30", headers=editor_headers)
        assert comparison_response.status_code == 201, comparison_response.text
        comparison = comparison_response.json()

        compared = client.get(
            "/api/performance/snapshots/compare",
            params={
                "baseline_id": baseline["id"],
                "comparison_id": comparison["id"],
            },
            headers=editor_headers,
        )
        assert compared.status_code == 200, compared.text
        result = compared.json()
        assert result["baseline"]["id"] == baseline["id"]
        assert result["comparison"]["id"] == comparison["id"]

        metrics = {item["metric"]: item for item in result["metrics"]}
        published = metrics["editorial.articles_published"]
        assert published["baseline_value"] == 1
        assert published["comparison_value"] == 0
        assert published["absolute_change"] == -1
        assert published["percent_change"] == -100

        retracted = metrics["editorial.published_articles_retracted"]
        assert retracted["baseline_value"] == 0
        assert retracted["comparison_value"] == 1
        assert retracted["absolute_change"] == 1
        assert retracted["percent_change"] is None

        same_snapshot = client.get(
            "/api/performance/snapshots/compare",
            params={"baseline_id": baseline["id"], "comparison_id": baseline["id"]},
            headers=editor_headers,
        )
        assert same_snapshot.status_code == 422

        wrong_window_response = client.post("/api/performance/snapshots?days=7", headers=editor_headers)
        assert wrong_window_response.status_code == 201, wrong_window_response.text
        wrong_window = client.get(
            "/api/performance/snapshots/compare",
            params={
                "baseline_id": baseline["id"],
                "comparison_id": wrong_window_response.json()["id"],
            },
            headers=editor_headers,
        )
        assert wrong_window.status_code == 422

        missing = client.get(
            "/api/performance/snapshots/compare",
            params={"baseline_id": baseline["id"], "comparison_id": "00000000-0000-0000-0000-000000000000"},
            headers=editor_headers,
        )
        assert missing.status_code == 404

        _, reader_headers = create_user(
            client,
            factory,
            "performance-compare-reader@example.com",
            "a-long-performance-compare-reader-password",
            "reader",
        )
        forbidden = client.get(
            "/api/performance/snapshots/compare",
            params={"baseline_id": baseline["id"], "comparison_id": comparison["id"]},
            headers=reader_headers,
        )
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_performance_snapshot_comparison_requires_same_window_and_returns_kpi_deltas():
    client, engine, factory = setup_client()
    try:
        editor_id, editor_headers = create_user(
            client,
            factory,
            "performance-compare-editor@example.com",
            "a-long-performance-compare-editor-password",
            "editor_in_chief",
        )
        reporter_id, _ = create_user(
            client,
            factory,
            "performance-compare-reporter@example.com",
            "a-long-performance-compare-reporter-password",
            "reporter",
        )
        seed_performance_data(factory, editor_id, reporter_id)

        baseline_response = client.post("/api/performance/snapshots?days=30", headers=editor_headers)
        assert baseline_response.status_code == 201, baseline_response.text
        baseline = baseline_response.json()

        with factory() as db:
            article = db.scalar(select(NewsArticle).where(NewsArticle.slug == "performance-fixture-story"))
            assert article is not None
            article.retracted_at = datetime.now(timezone.utc)
            db.commit()

        comparison_response = client.post("/api/performance/snapshots?days=30", headers=editor_headers)
        assert comparison_response.status_code == 201, comparison_response.text
        comparison = comparison_response.json()

        compared = client.get(
            "/api/performance/snapshots/compare",
            params={
                "baseline_id": baseline["id"],
                "comparison_id": comparison["id"],
            },
            headers=editor_headers,
        )
        assert compared.status_code == 200, compared.text
        result = compared.json()
        assert result["baseline"]["id"] == baseline["id"]
        assert result["comparison"]["id"] == comparison["id"]

        metrics = {item["metric"]: item for item in result["metrics"]}
        published = metrics["editorial.articles_published"]
        assert published["baseline_value"] == 1
        assert published["comparison_value"] == 0
        assert published["absolute_change"] == -1
        assert published["percent_change"] == -100

        retracted = metrics["editorial.published_articles_retracted"]
        assert retracted["baseline_value"] == 0
        assert retracted["comparison_value"] == 1
        assert retracted["absolute_change"] == 1
        assert retracted["percent_change"] is None

        same_snapshot = client.get(
            "/api/performance/snapshots/compare",
            params={"baseline_id": baseline["id"], "comparison_id": baseline["id"]},
            headers=editor_headers,
        )
        assert same_snapshot.status_code == 422

        wrong_window_response = client.post("/api/performance/snapshots?days=7", headers=editor_headers)
        assert wrong_window_response.status_code == 201, wrong_window_response.text
        wrong_window = client.get(
            "/api/performance/snapshots/compare",
            params={
                "baseline_id": baseline["id"],
                "comparison_id": wrong_window_response.json()["id"],
            },
            headers=editor_headers,
        )
        assert wrong_window.status_code == 422

        missing = client.get(
            "/api/performance/snapshots/compare",
            params={"baseline_id": baseline["id"], "comparison_id": "00000000-0000-0000-0000-000000000000"},
            headers=editor_headers,
        )
        assert missing.status_code == 404

        _, reader_headers = create_user(
            client,
            factory,
            "performance-compare-reader@example.com",
            "a-long-performance-compare-reader-password",
            "reader",
        )
        forbidden = client.get(
            "/api/performance/snapshots/compare",
            params={"baseline_id": baseline["id"], "comparison_id": comparison["id"]},
            headers=reader_headers,
        )
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
