from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import create_app


def test_single_origin_spa_serving_and_api_404_preservation(tmp_path: Path) -> None:
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    (tmp_path / "index.html").write_text("<html><body>UPkeep SPA</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok')", encoding="utf-8")

    with patch.object(settings, "STATIC_DIR", str(tmp_path)):
        client = TestClient(create_app())

        root = client.get("/")
        assert root.status_code == 200
        assert "UPkeep SPA" in root.text
        assert root.headers.get("x-content-type-options") == "nosniff"
        assert root.headers.get("x-frame-options") == "DENY"

        deep = client.get("/dependencies/00000000-0000-4000-8000-000000000100")
        assert deep.status_code == 200
        assert "UPkeep SPA" in deep.text

        asset = client.get("/assets/app.js")
        assert asset.status_code == 200
        assert "immutable" in asset.headers.get("cache-control", "")

        missing_api = client.get("/api/does-not-exist")
        assert missing_api.status_code == 404
        assert missing_api.json() == {"detail": "Not Found"}
        assert missing_api.headers.get("cache-control") == "no-store"

        traversal = client.get("/..%2F..%2Fetc%2Fpasswd")
        assert traversal.status_code == 404

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.headers.get("cache-control") == "no-store"
