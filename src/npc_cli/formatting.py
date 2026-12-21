from __future__ import annotations

from collections.abc import Sequence

from pynintendoparental.device import Device

DEVICE_HEADERS = ("#", "Name", "Device ID", "Model", "Limit", "Today", "Extra", "Remaining")
EXTRA_DURATIONS = (15, 30, 60)
DEFAULT_EXTRA_MINUTES = 30


class InputError(Exception):
    pass


def format_time(value: int | float | None) -> str:
    if value is None:
        return "unknown"
    minutes = int(value)
    if minutes < 0:
        return "unlimited"
    return f"{minutes} min"


def device_row(device: Device) -> tuple[str, ...]:
    return (
        str(device.name),
        str(device.device_id),
        str(device.model),
        format_time(device.limit_time),
        format_time(device.today_playing_time),
        format_time(device.extra_playing_time),
        format_time(device.today_time_remaining),
    )


def format_extra_duration(minutes: int) -> str:
    if minutes == 60:
        return "1 hour"
    return f"{minutes} minutes"


def next_extra_duration(minutes: int) -> int:
    try:
        index = EXTRA_DURATIONS.index(minutes)
    except ValueError:
        return DEFAULT_EXTRA_MINUTES
    return EXTRA_DURATIONS[(index + 1) % len(EXTRA_DURATIONS)]


def format_devices(devices: Sequence[Device]) -> str:
    if not devices:
        return "No devices found."

    rows = [(str(number), *device_row(device)) for number, device in enumerate(devices, start=1)]
    widths = [
        max([len(header), *(len(row[index]) for row in rows)])
        for index, header in enumerate(DEVICE_HEADERS)
    ]
    header_line = "  ".join(
        header.ljust(width)
        for header, width in zip(DEVICE_HEADERS, widths, strict=True)
    )
    separator = "  ".join("-" * width for width in widths)
    row_lines = [
        "  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True))
        for row in rows
    ]
    return "\n".join([header_line, separator, *row_lines])


def parse_daily_limit(raw: str) -> int:
    try:
        minutes = int(raw.strip())
    except ValueError as exc:
        raise InputError("Daily limit must be a whole number of minutes.") from exc
    if not -1 <= minutes <= 360:
        raise InputError("Daily limit must be between 0 and 360 minutes, or -1 to remove it.")
    return minutes
