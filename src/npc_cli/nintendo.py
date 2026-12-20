from __future__ import annotations

import aiohttp
from pynintendoparental import NintendoParental
from pynintendoparental.authenticator import Authenticator
from pynintendoparental.device import Device

TIMEZONE = "Europe/London"
LANG = "en-GB"


class NintendoError(Exception):
    pass


def create_login_authenticator(session: aiohttp.ClientSession) -> Authenticator:
    return Authenticator(client_session=session)


async def complete_login(auth: Authenticator, response_url: str) -> str:
    await auth.async_complete_login(response_url)
    token = auth.session_token
    if not isinstance(token, str) or not token.strip():
        raise RuntimeError("Login did not return a session token.")
    return token.strip()


async def fetch_devices(session: aiohttp.ClientSession, token: str) -> list[Device]:
    auth = Authenticator(session_token=token, client_session=session)
    await auth.async_complete_login(use_session_token=True)
    client = NintendoParental(auth, TIMEZONE, LANG)
    await client.discover_devices()
    devices = list(client.devices.values())
    for device in devices:
        await device.update(monthly_summary=False)
    return devices


def get_parental_code(device: Device) -> str:
    code = device.parental_control_settings.get("unlockCode")
    if code is None or isinstance(code, bool) or not isinstance(code, (str, int)):
        raise NintendoError(f"No parental code found for {device.name} ({device.device_id}).")
    value = str(code).strip()
    if not value:
        raise NintendoError(f"No parental code found for {device.name} ({device.device_id}).")
    return value


async def set_daily_limit(device: Device, minutes: int) -> None:
    await device.update_max_daily_playtime(minutes)


async def reset_extra_time(device: Device) -> None:
    await device.cancel_extra_time()
