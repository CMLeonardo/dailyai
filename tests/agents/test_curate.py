import asyncio
import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from claude_agent_sdk import ClaudeAgentOptions, ProcessError, ResultMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.config import StageConfig
from agents.orchestrator.curate import run
from agents.validator.rules import hard_violations
from api.models import AgentRun, ContentItem, Digest, Source, User
from api.services.digests import local_today

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)  # 09:00 in São Paulo
TODAY = date(2026, 11, 3)
TOKEN = "fake-oauth-token-for-tests"  # noqa: S105 - test value
STAGES = {
    "curator": StageConfig(model="claude-opus-5-5", max_turns=2, max_items=30),
    "opening": StageConfig(model="claude-sonnet-5-5", max_turns=2, max_items=1),
}
OPENING = "Hoje o destaque é como times estão colocando agentes em produção com segurança."

Answer = Callable[[dict[str, Any]], Any]


class FakeClaude:
    """Routes by system prompt: curator answers come from `curator`, opening is fixed."""

    def __init__(self, curator: Answer, opening: Any = None) -> None:
        self.curator = curator
        self.opening = opening if opening is not None else {"opening_pt": OPENING}
        self.curator_prompts: list[dict[str, Any]] = []

    def __call__(self, *, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Any]:
        data = json.loads(prompt.split("\n", 1)[1])
        if "final curator" in str(options.system_prompt):
            self.curator_prompts.append(data)
            answer = self.curator(data)
        else:
            answer = self.opening

        async def stream() -> AsyncIterator[Any]:
            if isinstance(answer, Exception):
                raise answer
            yield ResultMessage(
                subtype="success",
                duration_ms=5,
                duration_api_ms=4,
                is_error=False,
                num_turns=2,
                session_id="s",
                total_cost_usd=0.01,
                usage={"input_tokens": 500, "output_tokens": 80},
                structured_output=answer,
            )

        return stream()


SPEC = [  # (title, source, format, minutes, topic, score)
    ("Agents in production", "infoq", "text", 10, "ai_agents", 9.0),
    ("New model release", "openai-news", "text", 8, "ai_evolution", 8.5),
    ("Architecture talk", "yt-goto", "video", 14, "software_engineering", 8.0),
    ("Spec-driven development", "linkedin-pulse", "text", 7, "emerging_methods", 7.5),
    ("Daily dev tools", "devto", "text", 6, "software_development", 7.0),
    ("Big paper", "arxiv-cs-ai", "paper", 30, "ai_evolution", 6.5),
    ("Second paper", "arxiv-cs-se", "paper", 30, "software_engineering", 6.0),
]


def _seed(factory: Callable[[], Session], *, with_user: bool = True) -> dict[str, int]:
    with factory() as session:
        if with_user:
            session.add(
                User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=NOW)
            )
        sources: dict[str, Source] = {}
        ids: dict[str, int] = {}
        for n, (title, src, fmt, minutes, topic, score) in enumerate(SPEC):
            if src not in sources:
                sources[src] = Source(
                    type="rss",
                    name=src,
                    url=f"https://{src}.example.com",
                    language="en",
                    active=True,
                    weight=1.0,
                    max_items=20,
                )
                session.add(sources[src])
                session.flush()
            item = ContentItem(
                source_id=sources[src].id,
                canonical_url=f"https://example.com/{n}",
                title_hash=f"h{n}",
                title=title,
                format=fmt,
                language="en",
                minutes=minutes,
                collected_at=NOW,
                relevant=True,
                topic=topic,
                level="intermediate",
                score=score,
                triaged_at=NOW,
                summary_pt=f"Resumo de {title}.",
                summarized_at=NOW,
            )
            session.add(item)
            session.flush()
            ids[title] = item.id
        session.commit()
        return ids


def _good_choice(ids: dict[str, int]) -> list[dict[str, Any]]:
    titles = [
        "Agents in production",
        "New model release",
        "Architecture talk",
        "Spec-driven development",
    ]  # 39 min, 4 topics, 1 video
    return [{"id": ids[t], "reason_pt": f"Porque {t} importa hoje."} for t in titles]


def _run(factory: Callable[[], Session], fake: FakeClaude, **kwargs: Any) -> Any:
    return asyncio.run(
        run(factory, stages=STAGES, oauth_token=TOKEN, query_fn=fake, clock=lambda: NOW, **kwargs)
    )


def _digest(factory: Callable[[], Session]) -> Digest:
    with factory() as session:
        digest = session.scalars(select(Digest)).one()
        _ = [(di.item.title, di.item.source.name) for di in digest.items]  # load while open
        return digest


def test_valid_curator_answer_becomes_the_pill(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    fake = FakeClaude(lambda data: {"items": _good_choice(ids)})

    (result,) = _run(sqlite_session_factory, fake)

    assert (result.status, result.method, result.items, result.total_minutes) == (
        "ready",
        "curator",
        4,
        39,
    )
    digest = _digest(sqlite_session_factory)
    assert digest.date == TODAY
    assert digest.opening == OPENING
    assert [di.position for di in digest.items] == [1, 2, 3, 4]
    assert digest.items[0].reason == "Porque Agents in production importa hoje."
    assert len(fake.curator_prompts) == 1
    # 30-minute papers fit as anchors (ADR 0003): every candidate is offered.
    assert {c["id"] for c in fake.curator_prompts[0]["candidates"]} == set(ids.values())
    with sqlite_session_factory() as session:
        stages = [r.stage for r in session.scalars(select(AgentRun).order_by(AgentRun.id))]
    assert stages == ["curator", "opening"]


def test_invalid_answer_is_reprocessed_with_violations(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    too_short = [{"id": ids["Daily dev tools"], "reason_pt": "x"}]  # 6 min
    answers = [{"items": too_short}, {"items": _good_choice(ids)}]
    fake = FakeClaude(lambda data: answers.pop(0))

    (result,) = _run(sqlite_session_factory, fake)

    assert (result.status, result.method) == ("ready", "curator")
    second = fake.curator_prompts[1]
    assert second["previous_attempt"] == [ids["Daily dev tools"]]
    assert any("at least 30" in v for v in second["violations"])


def test_repair_after_three_bad_answers(sqlite_session_factory: Callable[[], Session]) -> None:
    ids = _seed(sqlite_session_factory)
    bad = {
        "items": [
            {"id": ids["Big paper"], "reason_pt": "x"},
            {"id": ids["Second paper"], "reason_pt": "y"},
        ]
    }
    fake = FakeClaude(lambda data: bad)

    (result,) = _run(sqlite_session_factory, fake)

    assert (result.status, result.method) == ("ready", "repaired")
    assert len(fake.curator_prompts) == 3
    digest = _digest(sqlite_session_factory)
    with sqlite_session_factory() as session:
        from agents.curator.candidates import load_candidates

        # Candidates were all of SPEC; re-validate the stored pill against them.
        everything = {c.id: c for c in load_candidates(session, 999, NOW, 30)}
    assert hard_violations([di.item_id for di in digest.items], everything) == []
    assert all(di.reason for di in digest.items)


def test_curator_errors_still_produce_a_repaired_pill(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _seed(sqlite_session_factory)
    fake = FakeClaude(lambda data: ProcessError("crash", exit_code=1))
    (result,) = _run(sqlite_session_factory, fake)
    assert (result.status, result.method) == ("ready", "repaired")
    with sqlite_session_factory() as session:
        errors = [
            r.error for r in session.scalars(select(AgentRun).where(AgentRun.stage == "curator"))
        ]
    assert errors == ["ProcessError"] * 3


def test_opening_failure_does_not_block_the_pill(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    fake = FakeClaude(
        lambda data: {"items": _good_choice(ids)}, opening=ProcessError("x", exit_code=1)
    )
    (result,) = _run(sqlite_session_factory, fake)
    assert result.status == "ready"
    assert _digest(sqlite_session_factory).opening is None


def test_items_never_repeat_across_days(sqlite_session_factory: Callable[[], Session]) -> None:
    ids = _seed(sqlite_session_factory)
    _run(sqlite_session_factory, FakeClaude(lambda data: {"items": _good_choice(ids)}))
    fake = FakeClaude(lambda data: {"items": []})
    _run(sqlite_session_factory, fake, day=date(2026, 11, 4))

    offered = {c["id"] for c in fake.curator_prompts[0]["candidates"]}
    assert offered.isdisjoint({c["id"] for c in _good_choice(ids)})


def test_ready_pill_is_not_rebuilt_without_force(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    _run(sqlite_session_factory, FakeClaude(lambda data: {"items": _good_choice(ids)}))
    fake = FakeClaude(lambda data: {"items": _good_choice(ids)})

    (again,) = _run(sqlite_session_factory, fake)
    assert again.status == "skipped" and fake.curator_prompts == []

    (forced,) = _run(sqlite_session_factory, fake, force=True)
    assert forced.status == "ready"
    assert len(fake.curator_prompts) == 1  # items of the replaced pill were offered again


def test_not_enough_material_marks_the_day_failed(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    with sqlite_session_factory() as session:
        session.add(User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=NOW))
        session.commit()
    (result,) = _run(sqlite_session_factory, FakeClaude(lambda data: {"items": []}))
    assert result.status == "failed"
    assert _digest(sqlite_session_factory).status == "failed"


def test_local_day_follows_sao_paulo_not_utc() -> None:
    late_utc = datetime(2026, 11, 4, 2, 30, tzinfo=UTC)  # 23:30 on Nov 3 in São Paulo
    assert local_today("America/Sao_Paulo", late_utc) == date(2026, 11, 3)
    after_midnight = datetime(2026, 11, 4, 3, 30, tzinfo=UTC)  # 00:30 on Nov 4
    assert local_today("America/Sao_Paulo", after_midnight) == date(2026, 11, 4)


def test_reasons_are_trimmed_and_missing_ones_filled(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    choice = _good_choice(ids)
    choice[0]["reason_pt"] = "x" * 500
    _run(sqlite_session_factory, FakeClaude(lambda data: {"items": choice}))
    digest = _digest(sqlite_session_factory)
    assert len(digest.items[0].reason) == 200


@pytest.mark.integration
def test_digest_unique_per_user_and_day_in_postgres(
    pg_session_factory: Callable[[], Session],
) -> None:
    from sqlalchemy.exc import IntegrityError

    with pg_session_factory() as session:
        user = User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=NOW)
        session.add(user)
        session.flush()
        session.add(Digest(user_id=user.id, date=TODAY, status="failed", generated_at=NOW))
        session.flush()
        session.add(Digest(user_id=user.id, date=TODAY, status="failed", generated_at=NOW))
        with pytest.raises(IntegrityError):
            session.flush()


def test_items_over_40_minutes_are_not_offered(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    with sqlite_session_factory() as session:
        source = Source(
            type="youtube",
            name="yt-long",
            url="https://yt.example.com",
            language="en",
            active=True,
            weight=1.0,
            max_items=3,
        )
        session.add(source)
        session.flush()
        long_talk = ContentItem(
            source_id=source.id,
            canonical_url="https://example.com/long",
            title_hash="hl",
            title="Two-hour keynote",
            format="video",
            language="en",
            minutes=68,
            collected_at=NOW,
            relevant=True,
            topic="ai_agents",
            level="advanced",
            score=10.0,
            triaged_at=NOW,
            summary_pt="Resumo.",
            summarized_at=NOW,
        )
        session.add(long_talk)
        session.commit()
        long_id = long_talk.id
    fake = FakeClaude(lambda data: {"items": _good_choice(ids)})
    _run(sqlite_session_factory, fake)
    offered = {c["id"] for c in fake.curator_prompts[0]["candidates"]}
    assert long_id not in offered
    assert ids["Big paper"] in offered  # 30 min: a valid anchor


def test_anchor_pill_from_the_curator_is_accepted(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    ids = _seed(sqlite_session_factory)
    # anchor paper 30 + video 14 + two texts of other topics (6 + 7) = 57 min
    picks = ["Big paper", "Architecture talk", "Daily dev tools", "Spec-driven development"]
    fake = FakeClaude(
        lambda data: {"items": [{"id": ids[p], "reason_pt": f"Por {p}."} for p in picks]}
    )
    (result,) = _run(sqlite_session_factory, fake)
    assert (result.status, result.method, result.total_minutes) == ("ready", "curator", 57)
