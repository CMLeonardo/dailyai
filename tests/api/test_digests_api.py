from collections.abc import Callable, Iterator
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from agents.orchestrator.show_digest import render
from api.db import get_session
from api.main import app
from api.models import ContentItem, Digest, DigestItem, Source, User
from api.services.digests import digest_view, local_today


def _client(factory: Callable[[], Session]) -> TestClient:
    def session() -> Iterator[Session]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = session
    return TestClient(app)


def _seed_pill(factory: Callable[[], Session], status: str = "ready") -> None:
    now = datetime.now(UTC)
    with factory() as session:
        user = User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=now)
        source = Source(
            type="rss",
            name="infoq",
            url="https://infoq.example.com",
            language="en",
            active=True,
            weight=1.0,
            max_items=20,
        )
        session.add_all([user, source])
        session.flush()
        item = ContentItem(
            source_id=source.id,
            canonical_url="https://example.com/a",
            title_hash="h",
            title="Agents in production",
            format="video",
            language="en",
            minutes=35,
            collected_at=now,
            relevant=True,
            topic="ai_agents",
            level="advanced",
            score=9.0,
            summary_pt="Resumo em português.",
        )
        session.add(item)
        session.flush()
        session.add(
            Digest(
                user_id=user.id,
                date=local_today(user.timezone),
                status=status,
                total_minutes=35,
                opening="Abertura do dia.",
                generated_at=now,
                items=[DigestItem(item_id=item.id, position=1, reason="Porque sim.")],
            )
        )
        session.commit()


def test_today_returns_404_without_a_pill(sqlite_session_factory: Callable[[], Session]) -> None:
    try:
        response = _client(sqlite_session_factory).get("/digests/today")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404
    assert response.json()["detail"] == "Nenhuma pílula pronta para hoje."


def test_today_returns_the_ready_pill_with_portuguese_labels(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _seed_pill(sqlite_session_factory)
    try:
        response = _client(sqlite_session_factory).get("/digests/today")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    body = response.json()
    assert (body["total_minutes"], body["opening"]) == (35, "Abertura do dia.")
    (item,) = body["items"]
    assert (item["format_label"], item["topic_label"], item["level_label"]) == (
        "vídeo",
        "Agentes de IA",
        "avançado",
    )
    assert item["url"] == "https://example.com/a"
    assert item["reason"] == "Porque sim."


def test_failed_pill_is_not_served(sqlite_session_factory: Callable[[], Session]) -> None:
    _seed_pill(sqlite_session_factory, status="failed")
    try:
        response = _client(sqlite_session_factory).get("/digests/today")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404


def test_terminal_rendering(sqlite_session_factory: Callable[[], Session]) -> None:
    _seed_pill(sqlite_session_factory)
    with sqlite_session_factory() as session:
        digest = session.query(Digest).one()
        text = render(digest_view(digest))
    assert "Pílula de" in text and "35 min" in text
    assert "1. Agents in production  [vídeo · 35 min · Agentes de IA · avançado · infoq]" in text
    assert "Por quê: Porque sim." in text
