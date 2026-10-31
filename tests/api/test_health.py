import pytest
from fastapi.testclient import TestClient

from api.main import app, get_db_checker


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_health_ok_with_db() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_returns_503_when_db_down() -> None:
    app.dependency_overrides[get_db_checker] = lambda: lambda: False
    try:
        response = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "db": "error"}
