from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import pytest
from textual.widgets import DataTable, Static

from npc_cli import tui


@dataclass
class FakeDevice:
    device_id: str
    name: str
    model: str = "Switch"
    limit_time: int | float | None = 120
    today_playing_time: int | float = 60
    extra_playing_time: int | None = None
    today_time_remaining: int | float = 60
    parental_control_settings: dict[str, Any] = field(
        default_factory=lambda: {"unlockCode": "1234"}
    )
    added: list[int] = field(default_factory=list)
    limits: list[int] = field(default_factory=list)
    cancelled: list[bool] = field(default_factory=list)

    async def add_extra_time(self, minutes: int) -> None:
        self.added.append(minutes)
        self.extra_playing_time = minutes
        self.today_time_remaining += minutes

    async def update_max_daily_playtime(self, minutes: int) -> None:
        self.limits.append(minutes)
        self.limit_time = -1 if minutes == -1 else minutes

    async def cancel_extra_time(self) -> None:
        self.cancelled.append(True)
        self.extra_playing_time = None
        self.today_time_remaining = 60


def make_app(monkeypatch: pytest.MonkeyPatch, devices: list[FakeDevice]) -> tui.NpcApp:
    async def fetch(_session: object, _token: str) -> list[FakeDevice]:
        return devices

    monkeypatch.setattr(tui, "fetch_devices", fetch)
    return tui.NpcApp("token")


def test_tui_lists_devices(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [
        FakeDevice("device-1", "Living Room"),
        FakeDevice("device-2", "Bedroom"),
    ]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            assert [device.name for device in app.devices] == ["Living Room", "Bedroom"]
            assert app.query_one("#devices", DataTable).row_count == 2

    asyncio.run(scenario())


def test_tui_extend_uses_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [FakeDevice("device-1", "Living Room")]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("e")
            await pilot.pause()
            assert isinstance(app.screen, tui.ConfirmScreen)
            await pilot.press("y")
            await pilot.pause()
            assert devices[0].added == [30]

    asyncio.run(scenario())


def test_tui_cycles_extra_duration(monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_app(monkeypatch, [FakeDevice("device-1", "Living Room")])

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()

            def status() -> str:
                return str(app.query_one("#status", Static).content)

            def extend_label() -> str:
                return app.screen.active_bindings["e"].binding.description

            assert app.extra_minutes == 30
            assert extend_label() == "Extend +30 minutes"
            await pilot.press("d")
            await pilot.pause()
            assert "1 hour" in status()
            assert extend_label() == "Extend +1 hour"
            await pilot.press("d")
            await pilot.pause()
            assert "15 minutes" in status()
            assert extend_label() == "Extend +15 minutes"
            await pilot.press("d")
            await pilot.pause()
            assert "30 minutes" in status()
            assert extend_label() == "Extend +30 minutes"

    asyncio.run(scenario())


def test_tui_extend_uses_cycled_duration(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [FakeDevice("device-1", "Living Room")]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("d")
            await pilot.pause()
            assert app.screen.active_bindings["e"].binding.description == "Extend +1 hour"
            await pilot.press("e")
            await pilot.pause()
            assert isinstance(app.screen, tui.ConfirmScreen)
            await pilot.press("y")
            await pilot.pause()
            assert devices[0].added == [60]

    asyncio.run(scenario())


def test_tui_cancel_extra_skips_when_inactive(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [FakeDevice("device-1", "Living Room")]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("x")
            await pilot.pause()
            assert devices[0].cancelled == []
            status = app.query_one("#status", Static).content
            assert "No extra playtime is active" in str(status)

    asyncio.run(scenario())


def test_tui_cancel_extra_cancels_when_active(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [FakeDevice("device-1", "Living Room", extra_playing_time=30)]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("x")
            await pilot.pause()
            assert isinstance(app.screen, tui.ConfirmScreen)
            await pilot.press("y")
            await pilot.pause()
            assert devices[0].cancelled == [True]
            assert devices[0].extra_playing_time is None

    asyncio.run(scenario())


def test_tui_set_limit_validates_and_updates(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [FakeDevice("device-1", "Living Room")]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("l")
            await pilot.pause()
            assert isinstance(app.screen, tui.InputScreen)
            await pilot.press("4", "0", "0", "enter")
            await pilot.pause()
            status = app.query_one("#status", Static).content
            assert "between 0 and 360" in str(status)
            await pilot.press("l")
            await pilot.pause()
            assert isinstance(app.screen, tui.InputScreen)
            await pilot.press("9", "0", "enter")
            await pilot.pause()
            assert isinstance(app.screen, tui.ConfirmScreen)
            await pilot.press("y")
            await pilot.pause()
            assert devices[0].limits == [90]

    asyncio.run(scenario())


def test_tui_show_code_opens_modal(monkeypatch: pytest.MonkeyPatch) -> None:
    devices = [FakeDevice("device-1", "Living Room")]
    app = make_app(monkeypatch, devices)

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p")
            await pilot.pause()
            assert isinstance(app.screen, tui.MessageScreen)
            assert "1234" in app.screen.message

    asyncio.run(scenario())


def test_tui_refresh_key_fetches_devices(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    devices = [FakeDevice("device-1", "Living Room")]

    async def fetch(_session: object, _token: str) -> list[FakeDevice]:
        calls.append(1)
        return devices

    monkeypatch.setattr(tui, "fetch_devices", fetch)
    app = tui.NpcApp("token")

    async def scenario() -> None:
        async with app.run_test() as pilot:
            await pilot.pause()
            initial = len(calls)
            await pilot.press("r")
            await pilot.pause()
            assert len(calls) > initial

    asyncio.run(scenario())
