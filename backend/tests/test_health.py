"""Foundation tests for configuration, secret redaction, and /api/health."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import redact_secrets
from app.db.session import DatabaseHealthResult
from app.main import create_app


def test_settings_mask_database_password() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://pipelinemind_app:supersecret@localhost:5432/pipelinemind"
    )
    assert "supersecret" not in settings.masked_database_url
    assert "pipelinemind_app:***@" in settings.masked_database_url


def test_redact_secrets_masks_credentials() -> None:
    raw = "Error connecting to postgresql+psycopg://user:my_pass@localhost:5432/db api_key=sk_12345"
    sanitized = redact_secrets(raw)
    assert "my_pass" not in sanitized
    assert "sk_12345" not in sanitized
    assert "api_key=***" in sanitized


def test_health_endpoint_healthy(monkeypatch) -> None:
    def fake_check() -> DatabaseHealthResult:
        return DatabaseHealthResult(
            connected=True,
            database_name="pipelinemind",
            database_user="pipelinemind_app",
            server_version="PostgreSQL 18.6",
        )

    monkeypatch.setattr("app.api.health.check_database_connectivity", fake_check)
    monkeypatch.setattr("app.main.check_database_connectivity", fake_check)

    client = TestClient(create_app())
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["database"]["connected"] is True
    assert body["database"]["database_name"] == "pipelinemind"
    assert body["database"]["database_user"] == "pipelinemind_app"


def test_health_endpoint_degraded_when_db_down(monkeypatch) -> None:
    def fake_fail() -> DatabaseHealthResult:
        return DatabaseHealthResult(connected=False, error="connection refused")

    monkeypatch.setattr("app.api.health.check_database_connectivity", fake_fail)
    monkeypatch.setattr("app.main.check_database_connectivity", fake_fail)

    client = TestClient(create_app())
    res = client.get("/api/health")
    assert res.status_code == 503
    body = res.json()
    assert body["status"] == "degraded"
    assert body["database"]["connected"] is False
    assert body["database"]["error"] == "connection refused"
