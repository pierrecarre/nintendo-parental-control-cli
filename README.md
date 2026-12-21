# Nintendo Parental Control CLI

A small CLI and full-screen TUI built on [pynintendoparental](https://github.com/pantherale0/pynintendoparental) that lists configured Nintendo Switch consoles, shows the parental PIN, extends today's playtime, and changes daily play limits.

## Install

```sh
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Sign in

```sh
npc login
```

Open the printed URL, sign in with your Nintendo account, then paste the URL from the "Select this person" page. The resulting session token is saved with owner-only permissions in:

- `$XDG_CONFIG_HOME/npc-cli/config.json`, or
- `~/.config/npc-cli/config.json`

## List devices

```sh
npc devices
```

## Extend today's playtime

```sh
npc extend
npc extend --minutes 15
npc extend --minutes 60
```

Select a numbered device and confirm. The duration can be `15`, `30` (default), or `60` minutes. This calls `add_extra_time()`, adding time to the current day only; it does not change the configured daily limit.

## Cancel today's extra playtime

```sh
npc cancel-extra
```

Select a numbered device and confirm to call `cancel_extra_time()`. If no extra playtime is active, the command exits without changing anything.

## Show the parental PIN

```sh
npc code
```

Select a numbered device to print its current parental control PIN (`unlockCode`). The code is displayed only and is not stored in the CLI config.

## Set the daily play limit

```sh
npc set-limit
```

Select a numbered device, enter a limit in minutes, and confirm. Valid values are `0`–`360`; enter `-1` to remove the limit. This calls `update_max_daily_playtime()`, so the change applies every day until changed again.

## Full-screen dashboard

```sh
npc tui
```

The dashboard lists all devices and refreshes automatically every 60 seconds. Select a device row, then use these keys:

- `d`: cycle the extra time duration: 15 minutes → 30 minutes → 1 hour
- `e`: add the selected duration to today's playtime
- `x`: cancel today's extra playtime
- `l`: set the daily play limit (`0`–`360`, or `-1` to remove it)
- `p`: show the parental PIN
- `r`: refresh now
- `q`: quit

The footer shows the selected duration next to `e`, for example `Extend +30 minutes`.

Confirmations and input use modal dialogs; actions are serialized with refreshes through a shared lock.

## Development

```sh
pip install -e '.[dev]'
pytest
ruff check .
mypy src
```

## Built with OpenCode and Big Pickle

This project was designed and implemented with [OpenCode](https://opencode.ai) using the Big Pickle model.
