from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence

import aiohttp
from pynintendoauth.exceptions import HttpException
from pynintendoparental.device import Device
from pynintendoparental.exceptions import DeviceError, NoDevicesFoundException

from . import __version__
from .config import ConfigError, config_path, load_session_token, save_session_token
from .nintendo import (
    NintendoError,
    complete_login,
    create_login_authenticator,
    fetch_devices,
    get_parental_code,
    reset_extra_time,
    set_daily_limit,
)

EXTRA_MINUTES = 30


class CliError(Exception):
    pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="npc",
        description="Manage Nintendo Switch parental controls.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--debug", action="store_true", help="Show full tracebacks on errors")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("login", help="Sign in and save a session token")
    commands.add_parser("devices", help="List configured consoles")
    commands.add_parser("extend", help="Add 30 minutes to a console's playtime today")
    commands.add_parser("code", help="Show the current parental control PIN")
    commands.add_parser("set-limit", help="Set the daily playtime limit")
    commands.add_parser("cancel-extra", help="Cancel today's extra playtime")
    return parser


def format_time(value: int | float | None) -> str:
    if value is None:
        return "unknown"
    minutes = int(value)
    if minutes < 0:
        return "unlimited"
    return f"{minutes} min"


def format_devices(devices: Sequence[Device]) -> str:
    headers = ("#", "Name", "Device ID", "Limit", "Today", "Extra", "Remaining")
    if not devices:
        return "No devices found."

    rows: list[tuple[str, ...]] = []
    for number, device in enumerate(devices, start=1):
        rows.append(
            (
                str(number),
                str(device.name),
                str(device.device_id),
                format_time(device.limit_time),
                format_time(device.today_playing_time),
                format_time(device.extra_playing_time),
                format_time(device.today_time_remaining),
            )
        )

    widths = [
        max([len(header), *(len(row[index]) for row in rows)])
        for index, header in enumerate(headers)
    ]
    header_line = "  ".join(
        header.ljust(width)
        for header, width in zip(headers, widths, strict=True)
    )
    separator = "  ".join("-" * width for width in widths)
    row_lines = [
        "  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True))
        for row in rows
    ]
    return "\n".join([header_line, separator, *row_lines])


def select_device(devices: Sequence[Device]) -> Device:
    if not devices:
        raise CliError("No devices found.")
    answer = input("Select a device number: ").strip()
    if not answer.isdigit():
        raise CliError("Selection must be a number from the list.")
    number = int(answer)
    if not 1 <= number <= len(devices):
        raise CliError(f"Selection must be between 1 and {len(devices)}.")
    return devices[number - 1]


def confirm(message: str) -> bool:
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in {"y", "yes"}


def parse_daily_limit(raw: str) -> int:
    try:
        minutes = int(raw.strip())
    except ValueError as exc:
        raise CliError("Daily limit must be a whole number of minutes.") from exc
    if not -1 <= minutes <= 360:
        raise CliError("Daily limit must be between 0 and 360 minutes, or -1 to remove it.")
    return minutes


async def run_login() -> int:
    async with aiohttp.ClientSession() as session:
        auth = create_login_authenticator(session)
        print("Open this URL in your browser and sign in to your Nintendo account:")
        print(auth.login_url)
        response_url = getpass.getpass("Paste the URL from the 'Select this person' page: ").strip()
        if not response_url:
            raise CliError("No redirect URL supplied.")
        token = await complete_login(auth, response_url)

    save_session_token(token)
    print(f"Session token saved to {config_path()}")
    return 0


async def run_devices() -> int:
    token = load_session_token()
    async with aiohttp.ClientSession() as session:
        devices = await fetch_devices(session, token)
    print(format_devices(devices))
    return 0


async def run_extend() -> int:
    token = load_session_token()
    async with aiohttp.ClientSession() as session:
        devices = await fetch_devices(session, token)
        print(format_devices(devices))
        device = select_device(devices)
        if not confirm(f"Add {EXTRA_MINUTES} minutes to {device.name} ({device.device_id})?"):
            print("Cancelled.")
            return 0

        before_extra = format_time(device.extra_playing_time)
        before_remaining = format_time(device.today_time_remaining)
        await device.add_extra_time(EXTRA_MINUTES)

    print(f"Added {EXTRA_MINUTES} minutes to {device.name}.")
    print(f"Extra time: {before_extra} -> {format_time(device.extra_playing_time)}")
    print(f"Remaining today: {before_remaining} -> {format_time(device.today_time_remaining)}")
    return 0


async def run_code() -> int:
    token = load_session_token()
    async with aiohttp.ClientSession() as session:
        devices = await fetch_devices(session, token)
        print(format_devices(devices))
        device = select_device(devices)
        code = get_parental_code(device)

    print(f"Parental code for {device.name} ({device.device_id}): {code}")
    return 0


async def run_set_limit() -> int:
    token = load_session_token()
    async with aiohttp.ClientSession() as session:
        devices = await fetch_devices(session, token)
        print(format_devices(devices))
        device = select_device(devices)
        raw_limit = input(
            f"Daily limit for {device.name} in minutes (0-360, or -1 to remove): "
        )
        minutes = parse_daily_limit(raw_limit)
        action = (
            f"Remove the daily limit for {device.name}"
            if minutes == -1
            else f"Set the daily limit for {device.name} to {minutes} minutes"
        )
        if not confirm(f"{action} ({device.device_id})?"):
            print("Cancelled.")
            return 0

        before = format_time(device.limit_time)
        await set_daily_limit(device, minutes)

    if minutes == -1:
        print(f"Daily limit removed for {device.name}.")
    else:
        print(f"Daily limit set to {minutes} minutes for {device.name}.")
    print(f"Daily limit: {before} -> {format_time(device.limit_time)}")
    return 0


async def run_cancel_extra() -> int:
    token = load_session_token()
    async with aiohttp.ClientSession() as session:
        devices = await fetch_devices(session, token)
        print(format_devices(devices))
        device = select_device(devices)
        if device.extra_playing_time is None:
            print(f"No extra playtime is active for {device.name} ({device.device_id}).")
            return 0

        before_extra = format_time(device.extra_playing_time)
        before_remaining = format_time(device.today_time_remaining)
        if not confirm(
            f"Cancel today's extra playtime for {device.name} ({device.device_id})?"
        ):
            print("Cancelled.")
            return 0

        await reset_extra_time(device)

    print(f"Extra playtime cancelled for {device.name}.")
    print(f"Extra time: {before_extra} -> {format_time(device.extra_playing_time)}")
    print(f"Remaining today: {before_remaining} -> {format_time(device.today_time_remaining)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "login":
            return asyncio.run(run_login())
        if args.command == "devices":
            return asyncio.run(run_devices())
        if args.command == "extend":
            return asyncio.run(run_extend())
        if args.command == "code":
            return asyncio.run(run_code())
        if args.command == "set-limit":
            return asyncio.run(run_set_limit())
        if args.command == "cancel-extra":
            return asyncio.run(run_cancel_extra())
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except (
        ConfigError,
        NintendoError,
        CliError,
        DeviceError,
        NoDevicesFoundException,
        HttpException,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if args.debug:
            raise
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if args.debug:
            raise
        return 1
    return 1
