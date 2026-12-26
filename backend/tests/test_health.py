from fastapi.testclient import TestClient

from app import __version__
from app.main import create_app

client = TestClient(create_app())


def test_health_returns_status_ok_and_version() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_health_responds_with_json_content_type() -> None:
    response = client.get("/api/health")

    assert response.headers["content-type"].startswith("application/json")


def test_health_rejects_post_with_405() -> None:
    response = client.post("/api/health")

    assert response.status_code == 405


def test_unknown_api_path_returns_404() -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
