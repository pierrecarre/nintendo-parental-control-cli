from __future__ import annotations

import stat
from pathlib import Path

import pytest

from npc_cli.config import ConfigError, config_path, load_session_token, save_session_token


def test_save_and_load_session_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    target = config_path()

    save_session_token("secret-token")

    assert load_session_token() == "secret-token"
    assert '"session_token": "secret-token"' in target.read_text(encoding="utf-8")
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert stat.S_IMODE(target.parent.stat().st_mode) == 0o700


def test_save_session_token_replaces_insecure_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    target = config_path()
    target.parent.mkdir(parents=True)
    target.write_text("{}", encoding="utf-8")
    target.chmod(0o644)

    save_session_token("secret-token")

    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_load_session_token_requires_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    with pytest.raises(ConfigError, match="Run `npc login`"):
        load_session_token()


def test_load_session_token_rejects_invalid_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    target = config_path()
    target.parent.mkdir(parents=True)
    target.write_text("not json", encoding="utf-8")

    with pytest.raises(ConfigError, match="not valid JSON"):
        load_session_token()


def test_load_session_token_rejects_empty_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    target = config_path()
    target.parent.mkdir(parents=True)
    target.write_text('{"session_token": ""}', encoding="utf-8")

    with pytest.raises(ConfigError, match="No session token"):
        load_session_token()
