# AGENTS.md

This file gives AI coding agents the context needed to work in this repository.

## Project

`nintendo-parental-control-cli` is an installable Python CLI and Textual TUI for Nintendo Switch parental controls, built on `pynintendoparental`.

The package entry point is `npc`. The CLI supports login, device listing, adding extra playtime, cancelling extra playtime, showing the parental PIN, setting the daily limit, and opening the TUI dashboard.

## Setup

Use Python 3.11 or newer. On this machine, the default `python3` is too old; use the existing `.venv` or Python 3.12.2 from pyenv.

```sh
test -x .venv/bin/python || /Users/pierre/.pyenv/versions/3.12.2/bin/python -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

After setup, use `.venv/bin/python`, `.venv/bin/pip`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`, and `.venv/bin/npc`.

## Layout

- `src/npc_cli/cli.py`: argparse parser, command dispatch, and interactive CLI flows.
- `src/npc_cli/tui.py`: Textual app, dashboard, key bindings, modals, and workers.
- `src/npc_cli/nintendo.py`: shared Nintendo API helpers for devices, PINs, limits, and extra time.
- `src/npc_cli/formatting.py`: shared device table formatting, duration helpers, and input validation.
- `src/npc_cli/config.py`: session token storage with owner-only permissions.
- `tests/`: CLI, config, and TUI tests using fakes/monkeypatching.
- `README.md`: user-facing install, command, and TUI documentation.
- `LICENSE`: MIT license.

## Commands

```sh
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/mypy src
.venv/bin/npc --help
.venv/bin/npc extend --help
```

Run all three checks after code changes. Fix lint, type, and test failures before reporting completion.

## Behavior notes

- `npc login` stores a session token in `$XDG_CONFIG_HOME/npc-cli/config.json` or `~/.config/npc-cli/config.json`; never commit tokens.
- `npc extend` adds extra playtime for today only. Durations are `15`, `30` (default), or `60` minutes via `--minutes`.
- The TUI cycles durations with `d`: 15 minutes → 30 minutes → 1 hour. `e` adds the selected duration.
- `npc set-limit` changes the configured daily limit permanently; valid values are `0`–`360`, or `-1` to remove it.
- `npc cancel-extra` and TUI `x` call `cancel_extra_time()` and do nothing when no extra playtime is active.
- `unlockCode` from `parental_control_settings` is the current parental PIN; display it, but do not store it.
- TUI network refresh and mutations share an `asyncio.Lock`.
- Textual screens that use `push_screen_wait()` must run inside a worker.

## Conventions

- Do not add code comments to source files.
- Reuse helpers in `formatting.py` and `nintendo.py` instead of duplicating logic between CLI and TUI.
- Keep tests offline: monkeypatch sessions, API helpers, and input rather than calling Nintendo services.
- Preserve the no-secret policy: no tokens, credentials, or PINs in files, logs, or commits.
- Update `README.md` and tests when user-visible behavior changes.
- Do not commit changes unless explicitly asked.
