from __future__ import annotations

from collections.abc import Iterator

import pytest

from npc_cli import cli
from npc_cli.formatting import format_extra_duration, next_extra_duration


class FakeDevice:
    def __init__(self, device_id: str, name: str) -> None:
        self.device_id = device_id
        self.name = name
        self.model = "Switch"
        self.limit_time = 120
        self.today_playing_time = 60
        self.extra_playing_time = None
        self.today_time_remaining = 60
        self.added: list[int] = []
        self.limits: list[int] = []
        self.cancelled: list[bool] = []
        self.parental_control_settings = {"unlockCode": "1234"}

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


class FakeAuth:
    login_url = "https://example.com/login"
    session_token = "saved-token"

    def __init__(self) -> None:
        self.response_url = ""

    async def async_complete_login(self, response_url: str) -> None:
        self.response_url = response_url


class DummySession:
    async def __aenter__(self) -> DummySession:
        return self

    async def __aexit__(self, *_args: object) -> bool:
        return False


@pytest.fixture
def devices() -> list[FakeDevice]:
    return [
        FakeDevice("device-1", "Living Room"),
        FakeDevice("device-2", "Bedroom"),
    ]


@pytest.fixture(autouse=True)
def no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.aiohttp, "ClientSession", DummySession)


@pytest.fixture
def fake_fetch(monkeypatch: pytest.MonkeyPatch, devices: list[FakeDevice]) -> None:
    async def fetch(_session: object, _token: str) -> list[FakeDevice]:
        return devices

    monkeypatch.setattr(cli, "fetch_devices", fetch)
    monkeypatch.setattr(cli, "load_session_token", lambda: "token")


def set_inputs(monkeypatch: pytest.MonkeyPatch, answers: list[str]) -> None:
    values: Iterator[str] = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(values))


def test_devices_lists_configured_consoles(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
) -> None:
    assert cli.main(["devices"]) == 0
    output = capsys.readouterr().out
    assert "Living Room" in output
    assert "Bedroom" in output
    assert "device-1" in output
    assert "120 min" in output


def test_extend_adds_thirty_minutes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["2", "y"])

    assert cli.main(["extend"]) == 0

    assert devices[1].added == [30]
    assert devices[0].added == []
    output = capsys.readouterr().out
    assert "Added 30 minutes to Bedroom." in output
    assert "Extra time: unknown -> 30 min" in output
    assert "Remaining today: 60 min -> 90 min" in output


@pytest.mark.parametrize(
    ("minutes", "expected_output"),
    [
        (15, "Added 15 minutes to Bedroom."),
        (60, "Added 1 hour to Bedroom."),
    ],
)
def test_extend_accepts_duration_flag(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
    minutes: int,
    expected_output: str,
) -> None:
    set_inputs(monkeypatch, ["2", "y"])

    assert cli.main(["extend", "--minutes", str(minutes)]) == 0

    assert devices[1].added == [minutes]
    assert expected_output in capsys.readouterr().out


def test_extend_rejects_unknown_duration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["extend", "--minutes", "45"])

    assert exc.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("current", "expected"),
    [
        (15, 30),
        (30, 60),
        (60, 15),
        (45, 30),
    ],
)
def test_next_extra_duration_cycles(current: int, expected: int) -> None:
    assert next_extra_duration(current) == expected


def test_format_extra_duration_uses_human_label() -> None:
    assert format_extra_duration(15) == "15 minutes"
    assert format_extra_duration(30) == "30 minutes"
    assert format_extra_duration(60) == "1 hour"


def test_extend_decline_does_not_mutate(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["1", "n"])

    assert cli.main(["extend"]) == 0

    assert devices[0].added == []
    assert "Cancelled." in capsys.readouterr().out


def test_extend_rejects_invalid_selection(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["9"])

    assert cli.main(["extend"]) == 1

    assert devices[0].added == []
    assert "between 1 and 2" in capsys.readouterr().err


def test_code_prints_parental_pin(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
) -> None:
    set_inputs(monkeypatch, ["1"])

    assert cli.main(["code"]) == 0

    assert "Parental code for Living Room (device-1): 1234" in capsys.readouterr().out


def test_code_reports_missing_pin(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    devices[0].parental_control_settings.pop("unlockCode")
    set_inputs(monkeypatch, ["1"])

    assert cli.main(["code"]) == 1

    assert "No parental code found" in capsys.readouterr().err


def test_set_limit_updates_daily_limit(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["2", "90", "y"])

    assert cli.main(["set-limit"]) == 0

    assert devices[1].limits == [90]
    assert devices[0].limits == []
    output = capsys.readouterr().out
    assert "Daily limit set to 90 minutes for Bedroom." in output
    assert "Daily limit: 120 min -> 90 min" in output


def test_set_limit_removes_daily_limit(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["1", "-1", "y"])

    assert cli.main(["set-limit"]) == 0

    assert devices[0].limits == [-1]
    output = capsys.readouterr().out
    assert "Daily limit removed for Living Room." in output
    assert "Daily limit: 120 min -> unlimited" in output


def test_set_limit_decline_does_not_mutate(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["1", "45", "n"])

    assert cli.main(["set-limit"]) == 0

    assert devices[0].limits == []
    assert "Cancelled." in capsys.readouterr().out


@pytest.mark.parametrize("answer", ["abc", "-2", "361", ""])
def test_set_limit_rejects_invalid_value(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
    answer: str,
) -> None:
    set_inputs(monkeypatch, ["1", answer])

    assert cli.main(["set-limit"]) == 1

    assert devices[0].limits == []
    assert "Daily limit must be" in capsys.readouterr().err


def test_cancel_extra_cancels_active_time(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    devices[0].extra_playing_time = 30
    devices[0].today_time_remaining = 90
    set_inputs(monkeypatch, ["1", "y"])

    assert cli.main(["cancel-extra"]) == 0

    assert devices[0].cancelled == [True]
    assert devices[0].extra_playing_time is None
    output = capsys.readouterr().out
    assert "Extra playtime cancelled for Living Room." in output
    assert "Extra time: 30 min -> unknown" in output
    assert "Remaining today: 90 min -> 60 min" in output


def test_cancel_extra_skips_when_no_time_active(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    set_inputs(monkeypatch, ["1"])

    assert cli.main(["cancel-extra"]) == 0

    assert devices[0].cancelled == []
    assert "No extra playtime is active for Living Room" in capsys.readouterr().out


def test_cancel_extra_decline_does_not_mutate(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_fetch: None,
    devices: list[FakeDevice],
) -> None:
    devices[0].extra_playing_time = 30
    devices[0].today_time_remaining = 90
    set_inputs(monkeypatch, ["1", "n"])

    assert cli.main(["cancel-extra"]) == 0

    assert devices[0].cancelled == []
    assert "Cancelled." in capsys.readouterr().out


def test_login_saves_token(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    auth = FakeAuth()
    saved: list[str] = []
    monkeypatch.setattr(cli, "create_login_authenticator", lambda _session: auth)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "https://example.com/select?code=1")
    monkeypatch.setattr(cli, "save_session_token", saved.append)

    assert cli.main(["login"]) == 0

    output = capsys.readouterr().out
    assert auth.login_url in output
    assert auth.response_url == "https://example.com/select?code=1"
    assert saved == ["saved-token"]
