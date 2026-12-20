from __future__ import annotations

import json
import os
from pathlib import Path

APP_NAME = "npc-cli"
CONFIG_FILENAME = "config.json"
XDG_CONFIG_HOME = "XDG_CONFIG_HOME"


class ConfigError(Exception):
    pass


def config_dir() -> Path:
    base = os.environ.get(XDG_CONFIG_HOME)
    if base:
        return Path(base) / APP_NAME
    return Path.home() / ".config" / APP_NAME


def config_path() -> Path:
    return config_dir() / CONFIG_FILENAME


def load_session_token(path: Path | None = None) -> str:
    target = path or config_path()
    try:
        content = target.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConfigError(f"No config found at {target}. Run `npc login` first.") from exc
    except OSError as exc:
        raise ConfigError(f"Could not read config at {target}: {exc}") from exc

    try:
        data = json.loads(content)
    except ValueError as exc:
        raise ConfigError(f"Config at {target} is not valid JSON. Run `npc login` again.") from exc

    token = data.get("session_token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise ConfigError(f"No session token in {target}. Run `npc login` again.")
    return token.strip()


def save_session_token(token: str, path: Path | None = None) -> None:
    if not token.strip():
        raise ConfigError("Login did not return a session token.")

    target = path or config_path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    handle = None
    try:
        handle = os.fdopen(descriptor, "w", encoding="utf-8")
        descriptor = -1
        json.dump({"session_token": token.strip()}, handle)
        handle.write("\n")
    except OSError as exc:
        raise ConfigError(f"Could not write config at {target}: {exc}") from exc
    finally:
        if handle is not None:
            handle.close()
        if descriptor >= 0:
            os.close(descriptor)

    os.chmod(target, 0o600)
