from fastapi.testclient import TestClient

from app.auth import AuthSettings
from app.main import create_app


def test_readyz_without_database_is_ready() -> None:
    with TestClient(create_app(AuthSettings())) as client:
        response = client.get("/readyz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["service"] == "praxis"
    assert body["checks"] == {"database": "not_configured"}


def test_readyz_with_unreachable_database_returns_503() -> None:
    app = create_app(
        AuthSettings(),
        database_url="postgresql+asyncpg://praxis:praxis@127.0.0.1:1/praxis",
    )
    with TestClient(app) as client:
        response = client.get("/readyz")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["checks"]["database"] == "error"


def test_readyz_is_public_when_auth_required() -> None:
    settings = AuthSettings(
        required=True,
        jwt_secret="test-secret-with-at-least-32-characters",
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
