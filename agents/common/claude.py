"""One structured Claude call on the Pro subscription (Agent SDK, no tools).

Fixed, versioned instructions go in the system prompt (first, cache-friendly); the
variable data goes in the user prompt as JSON and is treated as untrusted.
"""

from collections.abc import AsyncIterator, Callable
from typing import Any

from claude_agent_sdk import ClaudeAgentOptions, ResultError, ResultMessage, query

from agents.common.auth import ensure_no_api_billing
from agents.common.config import StageConfig
from agents.common.usage import StageUsage

QueryFn = Callable[..., AsyncIterator[Any]]


class StructuredRunError(Exception):
    """The call ended without valid structured output. Carries usage when known."""

    def __init__(self, label: str, usage: StageUsage | None = None) -> None:
        super().__init__(label)
        self.label = label
        self.usage = usage


def error_label(exc: BaseException) -> str:
    """Safe description: type and structured SDK fields only, never messages or stderr."""
    if isinstance(exc, StructuredRunError):
        return exc.label[:200]
    parts = [type(exc).__name__]
    if isinstance(exc, ResultError):
        parts.append(exc.terminal_reason or exc.subtype or "unknown")
        if exc.api_error_status is not None:
            parts.append(str(exc.api_error_status))
    return ":".join(parts)[:200]


def build_options(
    stage: StageConfig, *, system_prompt: str, schema: dict[str, Any], oauth_token: str
) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=stage.model,
        max_turns=stage.max_turns,
        tools=[],  # no built-in tools: the model only reads the data we send
        setting_sources=[],  # ignore any settings files (e.g. an apiKeyHelper)
        cwd="/tmp",  # noqa: S108 - read-only container; /tmp is the tmpfs scratch dir
        system_prompt=system_prompt,
        output_format={"type": "json_schema", "schema": schema},
        env={
            "CLAUDE_CODE_OAUTH_TOKEN": oauth_token,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_AGENT_SDK_CLIENT_APP": "dailyai-worker",
        },
    )


def _usage(stage_name: str, model: str, result: ResultMessage) -> StageUsage:
    usage: dict[str, Any] = result.usage or {}
    return StageUsage(
        stage=stage_name,
        model=model,
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
        cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
        cache_creation_tokens=int(usage.get("cache_creation_input_tokens") or 0),
        cost_usd=result.total_cost_usd,
    )


async def run_structured(
    *,
    stage_name: str,
    stage: StageConfig,
    system_prompt: str,
    prompt: str,
    schema: dict[str, Any],
    oauth_token: str,
    query_fn: QueryFn = query,
) -> tuple[dict[str, Any], StageUsage]:
    ensure_no_api_billing()
    options = build_options(
        stage, system_prompt=system_prompt, schema=schema, oauth_token=oauth_token
    )
    result: ResultMessage | None = None
    async for message in query_fn(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise StructuredRunError("NoResultMessage")
    usage = _usage(stage_name, stage.model, result)
    if result.is_error or not isinstance(result.structured_output, dict):
        raise StructuredRunError(f"ResultMessage:{result.subtype}", usage)
    return result.structured_output, usage
