import asyncio
from collections.abc import AsyncIterator, Callable
from decimal import Decimal
from typing import Any

import pytest
from claude_agent_sdk import ClaudeAgentOptions, ProcessError, ResultError, ResultMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.auth import ForbiddenApiKeyError
from agents.common.config import StageConfig
from agents.orchestrator.smoke import run_smoke
from api.models import AgentRun

STAGE = StageConfig(model="claude-haiku-5-5", max_turns=1, max_items=None)
FAKE_TOKEN = "fake-oauth-token-for-tests"  # noqa: S105 - test value


def _result(*, is_error: bool = False, subtype: str = "success") -> ResultMessage:
    return ResultMessage(
        subtype=subtype,
        duration_ms=10,
        duration_api_ms=8,
        is_error=is_error,
        num_turns=1,
        session_id="session-test",
        total_cost_usd=0.000123,
        usage={
            "input_tokens": 12,
            "output_tokens": 3,
            "cache_read_input_tokens": 100,
            "cache_creation_input_tokens": 5,
        },
        result="ok",
    )


def _fake_query(
    calls: list[ClaudeAgentOptions],
    *,
    result: ResultMessage | None = None,
    error: Exception | None = None,
) -> Callable[..., AsyncIterator[Any]]:
    async def _query(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Any]:
        calls.append(options)
        if error is not None:
            raise error
        yield result

    return _query


def _smoke(factory: Callable[[], Session], **kwargs: Any) -> AgentRun:
    return asyncio.run(run_smoke(factory, stage=STAGE, oauth_token=FAKE_TOKEN, **kwargs))


def test_success_records_usage(sqlite_session_factory: Callable[[], Session]) -> None:
    calls: list[ClaudeAgentOptions] = []
    run = _smoke(sqlite_session_factory, query_fn=_fake_query(calls, result=_result()))

    assert run.status == "success"
    assert (run.input_tokens, run.output_tokens) == (12, 3)
    assert (run.cache_read_tokens, run.cache_creation_tokens) == (100, 5)
    assert run.cost_usd == Decimal("0.000123")
    assert run.finished_at is not None
    with sqlite_session_factory() as session:
        assert session.scalars(select(AgentRun)).one().status == "success"


def test_options_use_oauth_token_and_no_tools(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    calls: list[ClaudeAgentOptions] = []
    _smoke(sqlite_session_factory, query_fn=_fake_query(calls, result=_result()))

    (options,) = calls
    assert options.model == "claude-haiku-5-5"
    assert options.max_turns == 1
    assert options.tools == []
    assert options.setting_sources == []
    assert options.env["CLAUDE_CODE_OAUTH_TOKEN"] == FAKE_TOKEN
    assert "ANTHROPIC_API_KEY" not in options.env


def test_error_result_is_recorded(sqlite_session_factory: Callable[[], Session]) -> None:
    result = _result(is_error=True, subtype="error_max_turns")
    run = _smoke(sqlite_session_factory, query_fn=_fake_query([], result=result))
    assert run.status == "error"
    assert run.error == "ResultMessage:error_max_turns"


def test_sdk_error_is_recorded_without_leaking(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    error = ProcessError(f"cli failed {FAKE_TOKEN}", exit_code=1, stderr=FAKE_TOKEN)
    run = _smoke(sqlite_session_factory, query_fn=_fake_query([], error=error))
    assert run.status == "error"
    assert run.error == "ProcessError"


def test_result_error_label_uses_structured_fields(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    error = ResultError(
        f"request failed {FAKE_TOKEN}",
        data={
            "subtype": "success",
            "terminal_reason": "api_error",
            "api_error_status": 401,
            "result": FAKE_TOKEN,
        },
    )
    run = _smoke(sqlite_session_factory, query_fn=_fake_query([], error=error))
    assert run.error == "ResultError:api_error:401"


def test_refuses_with_auth_token(
    sqlite_session_factory: Callable[[], Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "x")
    calls: list[ClaudeAgentOptions] = []
    with pytest.raises(ForbiddenApiKeyError):
        _smoke(sqlite_session_factory, query_fn=_fake_query(calls, result=_result()))
    assert calls == []


@pytest.mark.integration
def test_smoke_persists_in_postgres(pg_session_factory: Callable[[], Session]) -> None:
    run = _smoke(pg_session_factory, query_fn=_fake_query([], result=_result()))
    with pg_session_factory() as session:
        stored = session.get(AgentRun, run.id)
        assert stored is not None
        assert (stored.status, stored.output_tokens) == ("success", 3)
