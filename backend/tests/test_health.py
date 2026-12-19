import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app
from app.schemas.health import HealthResponse, RootResponse


def test_root_returns_200(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200


def test_root_returns_expected_welcome_payload(client: TestClient) -> None:
    response = client.get("/")
    payload = response.json()
    assert payload == {
        "message": "Welcome to UPkeep API",
        "status": "running",
    }
    parsed = RootResponse.model_validate(payload)
    assert parsed.status == "running"


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200


def test_health_contains_status_application_and_version(client: TestClient) -> None:
    response = client.get("/api/health")
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["application"] == "UPkeep API"
    assert payload["version"] == "0.2.0"


def test_health_matches_pydantic_schema(client: TestClient) -> None:
    response = client.get("/api/health")
    payload = response.json()
    parsed = HealthResponse.model_validate(payload)
    assert set(payload.keys()) == set(HealthResponse.model_fields.keys())
    assert parsed.status == "healthy"
    assert parsed.application == "UPkeep API"
    assert parsed.version == "0.2.0"


def test_cors_allows_configured_vite_origin(client: TestClient) -> None:
    response = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert response.headers.get("access-control-allow-credentials") == "true"


def test_cors_blocks_unconfigured_origin(client: TestClient) -> None:
    response = client.get(
        "/api/health",
        headers={"Origin": "https://untrusted.example.com"},
    )
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_settings_reject_wildcard_cors_origin() -> None:
    with pytest.raises(ValidationError):
        Settings(BACKEND_CORS_ORIGINS="*")


def test_unhandled_exception_does_not_leak_stack_trace() -> None:
    app = create_app()

    @app.get("/_test-error")
    def raise_error() -> None:
        raise RuntimeError("sensitive internal detail")

    test_client = TestClient(app, raise_server_exceptions=False)
    response = test_client.get("/_test-error")
    assert response.status_code == 500
    body = response.json()
    assert body == {"detail": "An unexpected internal error occurred."}
    assert "sensitive internal detail" not in response.text
    assert "Traceback" not in response.text
