from __future__ import annotations

import aiohttp
from pynintendoparental import NintendoParental
from pynintendoparental.authenticator import Authenticator
from pynintendoparental.device import Device

TIMEZONE = "Europe/London"
LANG = "en-GB"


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
