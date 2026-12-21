from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime

import aiohttp
from pynintendoparental.device import Device
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Static

from .config import load_session_token
from .formatting import (
    DEFAULT_EXTRA_MINUTES,
    DEVICE_HEADERS,
    InputError,
    device_row,
    format_extra_duration,
    next_extra_duration,
    parse_daily_limit,
)
from .nintendo import (
    fetch_devices,
    get_parental_code,
    reset_extra_time,
    set_daily_limit,
)

REFRESH_SECONDS = 60

DeviceOperation = Callable[[Device], Awaitable[None]]


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [
        Binding("y", "confirm", "Yes"),
        Binding("enter", "confirm", "Yes"),
        Binding("n", "cancel", "No"),
        Binding("escape", "cancel", "No"),
    ]

    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.message, id="question")
            with Horizontal(id="buttons"):
                yield Button("Yes", id="yes", variant="primary")
                yield Button("No", id="no")

    def on_mount(self) -> None:
        self.query_one("#yes", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_confirm(self) -> None:
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)


class InputScreen(ModalScreen[str | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, message: str, placeholder: str) -> None:
        super().__init__()
        self.message = message
        self.placeholder = placeholder

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.message, id="question")
            yield Input(id="value", placeholder=self.placeholder)
            with Horizontal(id="buttons"):
                yield Button("OK", id="ok", variant="primary")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self.query_one("#value", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok":
            self.dismiss(self.query_one("#value", Input).value)
        else:
            self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)

    def action_cancel(self) -> None:
        self.dismiss(None)


class MessageScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("enter", "close", "Close"),
        Binding("escape", "close", "Close"),
    ]

    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.message, id="question")
            with Horizontal(id="buttons"):
                yield Button("OK", id="ok", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#ok", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


async def extend_extra_time(device: Device, minutes: int) -> None:
    await device.add_extra_time(minutes)


class NpcApp(App[None]):
    CSS = """
    Screen {
        background: $surface;
    }

    #main {
        height: 1fr;
    }

    #devices {
        height: 1fr;
        border: round $primary;
    }

    #status {
        height: 3;
        padding: 0 1;
        background: $panel;
        content-align: left middle;
    }

    ConfirmScreen, InputScreen, MessageScreen {
        align: center middle;
    }

    #dialog {
        width: 70;
        height: auto;
        max-height: 80%;
        padding: 1 2;
        border: round $accent;
        background: $panel;
    }

    #question {
        padding: 1 0;
    }

    #buttons {
        height: auto;
        align: center middle;
    }

    Button {
        margin: 0 1;
    }
    """

    BINDINGS = [
        Binding("d", "cycle_extra_duration", "Duration"),
        Binding("e", "extend", f"Extend +{format_extra_duration(DEFAULT_EXTRA_MINUTES)}"),
        Binding("x", "cancel_extra", "Cancel extra"),
        Binding("l", "set_limit", "Set limit"),
        Binding("p", "show_code", "Show PIN"),
        Binding("r", "refresh", "Refresh"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, token: str, session: aiohttp.ClientSession | None = None) -> None:
        super().__init__()
        self.token = token
        self.session = session
        self.owns_session = session is None
        self.devices: list[Device] = []
        self.extra_minutes = DEFAULT_EXTRA_MINUTES
        self.lock = asyncio.Lock()

    def compose(self) -> ComposeResult:
        yield Header()
        with Vertical(id="main"):
            yield DataTable(id="devices")
            yield Static(
                f"Extra duration: {format_extra_duration(self.extra_minutes)}",
                id="status",
            )
        yield Footer()

    def on_mount(self) -> None:
        if self.session is None:
            self.session = aiohttp.ClientSession()
        table = self.query_one("#devices", DataTable)
        table.add_columns(*DEVICE_HEADERS[1:])
        self.run_worker(
            self.refresh_devices(),
            name="initial-refresh",
            group="npc",
            exclusive=True,
            exit_on_error=False,
        )
        self.set_interval(REFRESH_SECONDS, self.request_refresh)

    async def on_unmount(self) -> None:
        if self.owns_session and self.session is not None:
            await self.session.close()
            self.session = None

    def set_status(self, message: str) -> None:
        self.query_one("#status", Static).update(message)

    def update_extend_binding(self) -> None:
        description = f"Extend +{format_extra_duration(self.extra_minutes)}"
        bindings = self._bindings.key_to_bindings.get("e", [])
        self._bindings.key_to_bindings["e"] = [
            replace(binding, description=description, show=True) for binding in bindings
        ]
        self.refresh_bindings()

    def request_refresh(self) -> None:
        self.run_worker(
            self.refresh_devices(),
            name="refresh",
            group="npc",
            exclusive=True,
            exit_on_error=False,
        )

    def action_refresh(self) -> None:
        self.request_refresh()

    def action_cycle_extra_duration(self) -> None:
        self.extra_minutes = next_extra_duration(self.extra_minutes)
        self.set_status(f"Extra duration: {format_extra_duration(self.extra_minutes)}")
        self.update_extend_binding()

    async def refresh_devices(self) -> None:
        if self.session is None:
            self.set_status("No API session is available.")
            return
        self.set_status("Refreshing devices...")
        try:
            async with self.lock:
                devices = await fetch_devices(self.session, self.token)
        except Exception as exc:
            self.set_status(f"Refresh failed: {exc}")
            return
        self.devices = devices
        self.populate_table()
        self.set_status(f"Refreshed at {datetime.now():%H:%M:%S}")

    def populate_table(self) -> None:
        table = self.query_one("#devices", DataTable)
        table.clear()
        for device in self.devices:
            table.add_row(*device_row(device), key=device.device_id)

    def selected_device(self) -> Device | None:
        table = self.query_one("#devices", DataTable)
        if not self.devices or table.row_count == 0:
            return None
        index = table.cursor_row
        if not 0 <= index < len(self.devices):
            return None
        return self.devices[index]

    async def run_operation(
        self,
        device: Device,
        operation: DeviceOperation,
        *,
        busy_message: str,
        success_message: str,
    ) -> None:
        self.set_status(busy_message)
        try:
            async with self.lock:
                await operation(device)
        except Exception as exc:
            self.set_status(f"Error: {exc}")
            return
        self.populate_table()
        self.set_status(success_message)

    @work(group="npc-actions", exclusive=True, exit_on_error=False)
    async def action_extend(self) -> None:
        device = self.selected_device()
        if device is None:
            self.set_status("Select a device first.")
            return
        minutes = self.extra_minutes
        duration = format_extra_duration(minutes)
        confirmed = await self.push_screen_wait(
            ConfirmScreen(f"Add {duration} to {device.name}?")
        )
        if not confirmed:
            self.set_status("Cancelled.")
            return

        async def operation(target: Device) -> None:
            await extend_extra_time(target, minutes)

        await self.run_operation(
            device,
            operation,
            busy_message=f"Adding {duration} to {device.name}...",
            success_message=f"Added {duration} to {device.name}.",
        )

    @work(group="npc-actions", exclusive=True, exit_on_error=False)
    async def action_cancel_extra(self) -> None:
        device = self.selected_device()
        if device is None:
            self.set_status("Select a device first.")
            return
        if device.extra_playing_time is None:
            self.set_status(f"No extra playtime is active for {device.name}.")
            return
        confirmed = await self.push_screen_wait(
            ConfirmScreen(f"Cancel today's extra playtime for {device.name}?")
        )
        if not confirmed:
            self.set_status("Cancelled.")
            return
        await self.run_operation(
            device,
            reset_extra_time,
            busy_message=f"Cancelling extra playtime for {device.name}...",
            success_message=f"Extra playtime updated for {device.name}.",
        )

    @work(group="npc-actions", exclusive=True, exit_on_error=False)
    async def action_set_limit(self) -> None:
        device = self.selected_device()
        if device is None:
            self.set_status("Select a device first.")
            return
        raw = await self.push_screen_wait(
            InputScreen(f"Daily limit for {device.name} in minutes", "0-360, or -1 to remove")
        )
        if raw is None:
            self.set_status("Cancelled.")
            return
        try:
            minutes = parse_daily_limit(raw)
        except InputError as exc:
            self.set_status(str(exc))
            return

        if minutes == -1:
            action = f"Remove the daily limit for {device.name}?"
            success = f"Daily limit removed for {device.name}."
        else:
            action = f"Set the daily limit for {device.name} to {minutes} minutes?"
            success = f"Daily limit updated for {device.name}."
        confirmed = await self.push_screen_wait(ConfirmScreen(action))
        if not confirmed:
            self.set_status("Cancelled.")
            return

        async def operation(target: Device) -> None:
            await set_daily_limit(target, minutes)

        await self.run_operation(
            device,
            operation,
            busy_message=f"Updating the daily limit for {device.name}...",
            success_message=success,
        )

    @work(group="npc-actions", exclusive=True, exit_on_error=False)
    async def action_show_code(self) -> None:
        device = self.selected_device()
        if device is None:
            self.set_status("Select a device first.")
            return
        try:
            code = get_parental_code(device)
        except Exception as exc:
            self.set_status(f"Error: {exc}")
            return
        await self.push_screen_wait(
            MessageScreen(f"Parental code for {device.name}\n{code}")
        )


def run_tui() -> int:
    token = load_session_token()
    NpcApp(token).run()
    return 0
