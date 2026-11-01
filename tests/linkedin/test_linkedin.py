import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage
from fastmcp.exceptions import ToolError

from agents.collectors.mcp_client import connect
from agents.common.auth import ForbiddenApiKeyError
from linkedin_server import server
from linkedin_server.search import (
    PROMPT_FILE,
    SearchError,
    build_options,
    build_prompt,
    pulse_url,
    search_articles,
)

TOKEN = "fake-oauth-token-for-tests"  # noqa: S105 - test value
TODAY = datetime.now(UTC).date()


def _result(structured: Any, *, is_error: bool = False, subtype: str = "success") -> ResultMessage:
    return ResultMessage(
        subtype=subtype,
        duration_ms=10,
        duration_api_ms=8,
        is_error=is_error,
        num_turns=3,
        session_id="s",
        total_cost_usd=0.012,
        usage={"input_tokens": 900, "output_tokens": 250, "cache_read_input_tokens": 40},
        structured_output=structured,
    )


def _fake_query(
    result: ResultMessage, calls: list[ClaudeAgentOptions]
) -> Callable[..., AsyncIterator[Any]]:
    async def _query(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Any]:
        calls.append(options)
        yield result

    return _query


def _search(result: ResultMessage, calls: list[ClaudeAgentOptions] | None = None) -> dict[str, Any]:
    return asyncio.run(
        search_articles(
            topics=["AI agents"],
            since_days=2,
            max_results=10,
            model="claude-sonnet-5-5",
            max_turns=6,
            oauth_token=TOKEN,
            query_fn=_fake_query(result, calls if calls is not None else []),
        )
    )


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://www.linkedin.com/pulse/agents-in-prod-ana-souza/",
            "https://www.linkedin.com/pulse/agents-in-prod-ana-souza",
        ),
        (
            "https://br.linkedin.com/pulse/arquitetura-x?trk=feed",
            "https://www.linkedin.com/pulse/arquitetura-x",
        ),
        ("https://www.linkedin.com/posts/someone_activity-123", None),
        ("https://www.linkedin.com/in/someone", None),
        ("https://www.linkedin.com/pulse/", None),
        ("http://www.linkedin.com/pulse/insecure", None),
        ("https://linkedin.com.evil.example/pulse/x", None),
        ("https://medium.com/pulse/x", None),
        ("javascript:alert(1)", None),
    ],
)
def test_pulse_url(url: str, expected: str | None) -> None:
    assert pulse_url(url) == expected


def test_only_valid_recent_pulse_articles_are_returned() -> None:
    old = (TODAY - timedelta(days=30)).isoformat()
    structured = {
        "articles": [
            {
                "url": "https://www.linkedin.com/pulse/good-one",
                "title": "Good",
                "author": "Ana",
                "published_at": TODAY.isoformat(),
                "summary": "About agents.",
            },
            {"url": "https://www.linkedin.com/pulse/good-one/", "title": "Duplicate"},
            {"url": "https://evil.example.com/pulse/x", "title": "Injected"},
            {"url": "https://www.linkedin.com/pulse/no-title", "title": "  "},
            {"url": "https://www.linkedin.com/pulse/too-old", "title": "Old", "published_at": old},
            {
                "url": "https://www.linkedin.com/pulse/no-date",
                "title": "No date",
                "published_at": "sometime",
            },
            "not an object",
        ]
    }
    data = _search(_result(structured))

    assert [i["url"] for i in data["items"]] == [
        "https://www.linkedin.com/pulse/good-one",
        "https://www.linkedin.com/pulse/no-date",
    ]
    assert data["items"][0]["published_at"].startswith(TODAY.isoformat())
    assert data["items"][1]["published_at"] is None
    assert data["dropped"] == 5
    assert data["usage"] == {
        "input_tokens": 900,
        "output_tokens": 250,
        "cache_read_tokens": 40,
        "cache_creation_tokens": 0,
    }
    assert data["cost_usd"] == 0.012


def test_options_allow_only_web_search_and_use_oauth_token() -> None:
    calls: list[ClaudeAgentOptions] = []
    _search(_result({"articles": []}), calls)
    (options,) = calls
    assert options.tools == ["WebSearch"]
    assert options.allowed_tools == ["WebSearch"]
    assert options.setting_sources == []
    assert options.model == "claude-sonnet-5-5"
    assert options.output_format is not None and options.output_format["type"] == "json_schema"
    assert options.env["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN


def test_error_result_raises_search_error() -> None:
    with pytest.raises(SearchError, match="error_max_turns"):
        _search(_result(None, is_error=True, subtype="error_max_turns"))


def test_success_without_structured_output_is_an_error() -> None:
    with pytest.raises(SearchError):
        _search(_result(None))


def test_refuses_with_paid_api_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    with pytest.raises(ForbiddenApiKeyError):
        _search(_result({"articles": []}))


def test_prompt_has_fixed_instructions_first_and_request_last() -> None:
    prompt = build_prompt(["AI agents", "architecture"], 2, 5)
    assert PROMPT_FILE.exists()
    assert prompt.startswith(PROMPT_FILE.read_text(encoding="utf-8").strip())
    assert prompt.rstrip().endswith("AI agents; architecture.")
    assert "site:linkedin.com/pulse" in prompt


def test_build_options_keeps_token_out_of_prompt() -> None:
    options = build_options("claude-sonnet-5-5", 6, TOKEN)
    assert TOKEN not in build_prompt(["x"], 1, 1)
    assert options.max_turns == 6


def _call(arguments: dict[str, Any]) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with connect(server.mcp) as client:
            return await client.call("search_linkedin_articles", arguments)

    return asyncio.run(run())


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"model": "gpt-5"}, "Claude model"),
        ({"max_turns": 50}, "max_turns"),
        ({"topics": []}, "topics"),
    ],
)
def test_tool_validates_arguments(override: dict[str, Any], message: str) -> None:
    arguments = {
        "topics": ["AI"],
        "since_days": 2,
        "max_results": 5,
        "model": "claude-sonnet-5-5",
        "max_turns": 6,
        **override,
    }
    with pytest.raises(ToolError, match=message):
        _call(arguments)


def test_tool_reports_missing_token_secret(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN_FILE", str(tmp_path / "absent"))
    with pytest.raises(ToolError, match="not readable"):
        _call(
            {
                "topics": ["AI"],
                "since_days": 2,
                "max_results": 5,
                "model": "claude-sonnet-5-5",
                "max_turns": 6,
            }
        )
