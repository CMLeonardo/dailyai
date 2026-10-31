from pathlib import Path

import pytest

from agents.common.secrets import MissingSecretError, read_oauth_token


def test_reads_token_from_secret_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "token"
    secret.write_text("fake-oauth-token\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN_FILE", str(secret))
    assert read_oauth_token() == "fake-oauth-token"


def test_missing_secret_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN_FILE", str(tmp_path / "absent"))
    with pytest.raises(MissingSecretError, match="not readable"):
        read_oauth_token()


def test_empty_secret_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "token"
    secret.write_text("\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN_FILE", str(secret))
    with pytest.raises(MissingSecretError, match="empty"):
        read_oauth_token()
