import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> TestClient:
    """Return a FastAPI TestClient wired to a fresh application instance."""
    app = create_app()
    return TestClient(app)
