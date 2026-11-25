from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.db import get_session
from api.deps import get_clock
from api.main import app
from api.models import User


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def api(sqlite_session_factory: Callable[[], Session]) -> Iterator[tuple[TestClient, Clock]]:
    clock = Clock(datetime(2026, 11, 25, 12, tzinfo=UTC))  # 09:00 in São Paulo

    def session() -> Iterator[Session]:
        with sqlite_session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_clock] = lambda: clock
    with sqlite_session_factory() as s:
        s.add(User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=clock.now))
        s.commit()
    try:
        yield TestClient(app), clock
    finally:
        app.dependency_overrides.clear()


def test_full_study_flow(api: tuple[TestClient, Clock]) -> None:
    client, clock = api
    assert client.get("/study/sessions/open").json() == {"session": None}

    started = client.post("/study/sessions/start")
    assert started.status_code == 201
    session_id = started.json()["session"]["id"]
    assert client.post("/study/sessions/start").status_code == 200  # idempotent

    clock.now += timedelta(minutes=20)
    finished = client.post(
        f"/study/sessions/{session_id}/finish", json={"topics": ["ai_agents", "ai_agents"]}
    )
    assert finished.status_code == 200
    body = finished.json()
    assert (body["session"]["minutes"], body["session"]["topics"]) == (20, ["ai_agents"])
    assert (body["streak"]["current"], body["streak"]["today_valid"]) == (1, True)

    streak = client.get("/study/streak").json()
    assert (streak["current"], streak["record"], streak["state"]) == (1, 1, "active")

    corrected = client.patch(f"/study/sessions/{session_id}", json={"minutes": 10})
    assert corrected.json()["streak"]["today_valid"] is False

    history = client.get("/study/history?days=3").json()
    assert history["days"][-1]["minutes"] == 10


def test_errors_are_in_portuguese(api: tuple[TestClient, Clock]) -> None:
    client, _ = api
    missing = client.post("/study/sessions/999/finish", json={"topics": []})
    assert (missing.status_code, missing.json()["detail"]) == (
        404,
        "Sessão de estudo não encontrada.",
    )
    session_id = client.post("/study/sessions/start").json()["session"]["id"]
    bad = client.post(f"/study/sessions/{session_id}/finish", json={"topics": ["culinaria"]})
    assert bad.status_code == 422
    assert "Tema desconhecido" in bad.json()["detail"]
    assert client.get("/study/history?days=0").status_code == 422


def test_forgotten_session_is_closed_when_reading(api: tuple[TestClient, Clock]) -> None:
    client, clock = api
    client.post("/study/sessions/start")
    clock.now += timedelta(hours=5)
    assert client.get("/study/sessions/open").json() == {"session": None}
    streak = client.get("/study/streak").json()
    assert (streak["today_minutes"], streak["current"]) == (240, 1)


def test_no_user_yet(sqlite_session_factory: Callable[[], Session]) -> None:
    def session() -> Iterator[Session]:
        with sqlite_session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = session
    try:
        response = TestClient(app).get("/study/streak")
    finally:
        app.dependency_overrides.clear()
    assert (response.status_code, response.json()["detail"]) == (503, "Nenhum usuário cadastrado.")


def test_recent_sessions_newest_first(api: tuple[TestClient, Clock]) -> None:
    client, clock = api
    first = client.post("/study/sessions/start").json()["session"]["id"]
    clock.now += timedelta(minutes=20)
    client.post(f"/study/sessions/{first}/finish", json={"topics": ["ai_agents"]})
    clock.now += timedelta(hours=1)
    second = client.post("/study/sessions/start").json()["session"]["id"]
    sessions = client.get("/study/sessions?days=14").json()["sessions"]
    assert [s["id"] for s in sessions] == [second, first]
    assert sessions[0]["ended_at"] is None and sessions[1]["minutes"] == 20
    assert client.get("/study/sessions?days=0").status_code == 422
