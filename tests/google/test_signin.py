"""The sign-in command against the mock Google: passed with a test service."""

from __future__ import annotations

import asyncio
import logging
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
import yaml

from core.config import ROOT, Settings
from integrations.google import signin, tokens
from integrations.google.client import GoogleError
from tests.fakes.app import settings_for
from tests.fakes.google_app import google_env
from tests.fakes.google_server import CALENDAR_SCOPE, MAIL_SCOPE, MockGoogle
from tests.fakes.google_signin import browse


def visit(url: str) -> int:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=10) as response:
            response.read()
            return int(response.status)
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code


def run(settings: Settings, show: object = browse, wait: float = 20) -> None:
    asyncio.run(signin.sign_in(settings, show, port=0, wait_seconds=wait))  # type: ignore[arg-type]


def redirect_of(url: str) -> tuple[str, str]:
    query = parse_qs(urlsplit(url).query)
    return query["redirect_uri"][0], query["state"][0]


def in_background(work: Callable[[], None]) -> None:
    threading.Thread(target=work, daemon=True).start()


def test_a_callback_without_the_state_neither_signs_in_nor_stops_the_wait(tmp_path: Path) -> None:
    statuses: list[int] = []

    def show(url: str) -> None:
        redirect, state = redirect_of(url)

        def browser() -> None:
            for query in ("code=forged", "error=access_denied", "code=forged&state=", "state=" + state):
                statuses.append(visit(f"{redirect}/?{query}"))
            statuses.append(visit(url))

        in_background(browser)

    with MockGoogle() as google:
        run(settings_for(tmp_path, env=google_env(google.url)), show)
    assert statuses == [404, 404, 404, 404, 200]


def test_only_the_first_answer_counts_and_the_listener_then_closes(tmp_path: Path) -> None:
    seen: list[str] = []

    def show(url: str) -> None:
        redirect, state = redirect_of(url)
        seen.append(f"{redirect}/?code=second&state={state}")
        browse(url)

    with MockGoogle() as google:
        run(settings_for(tmp_path, env=google_env(google.url)), show)
        assert len(google.requests("/token")) == 1
    with pytest.raises(urllib.error.URLError):
        visit(seen[0])
    listener = signin._Listener(("127.0.0.1", 0), "s")
    with listener:
        listener.take({"code": "first"})
        listener.take({"code": "second"})
        assert listener.answer == {"code": "first"}


def test_a_silent_or_trickling_connection_holds_up_nothing(tmp_path: Path) -> None:
    open_sockets: list[socket.socket] = []
    stop = threading.Event()

    def show(url: str) -> None:
        port = urlsplit(redirect_of(url)[0]).port
        assert port
        silent, slow = (socket.create_connection(("127.0.0.1", port)) for _ in range(2))
        open_sockets.extend([silent, slow])

        def trickle() -> None:
            while not stop.wait(0.2):
                try:
                    slow.send(b"G")
                except OSError:
                    return

        in_background(trickle)
        browse(url)

    try:
        with MockGoogle() as google:
            started = time.monotonic()
            run(settings_for(tmp_path, env=google_env(google.url)), show)
            assert time.monotonic() - started < 4
        with MockGoogle() as google, pytest.raises(GoogleError, match="No answer came back"):
            run(
                settings_for(tmp_path, env=google_env(google.url)), lambda url: show_silent(url, open_sockets), wait=0.5
            )
    finally:
        stop.set()
        for held in open_sockets:
            held.close()


def show_silent(url: str, held: list[socket.socket]) -> None:
    held.append(socket.create_connection(("127.0.0.1", urlsplit(redirect_of(url)[0]).port or 0)))


def test_stopping_the_command_ends_the_wait(tmp_path: Path) -> None:
    """Ctrl-C cancels the task; the waiting thread must not keep the program running."""

    async def stopped() -> None:
        shown = asyncio.Event()
        settings = settings_for(tmp_path, env=google_env(""))
        task = asyncio.create_task(signin.sign_in(settings, lambda url: shown.set(), port=0, wait_seconds=60))
        await shown.wait()
        await asyncio.sleep(0.1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    started = time.monotonic()
    asyncio.run(stopped())  # it waits for the threads before returning
    assert time.monotonic() - started < 5


def test_the_mock_refuses_a_sign_in_without_pkce() -> None:
    """So that the sign-in tests prove the challenge and the verifier are sent and match."""
    with MockGoogle() as google:
        redirect = "http://127.0.0.1:1"
        asked = {
            "client_id": "example-client-id",
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": MAIL_SCOPE,
        }
        assert visit(f"{google.url}/o/oauth2/v2/auth?{urlencode(asked)}") == 400
        google.state.codes["a-code"] = {"code_challenge": "x" * 43, "redirect_uri": redirect}
        form = {
            "client_id": "example-client-id",
            "client_secret": "example-client-secret",
            "grant_type": "authorization_code",
            "code": "a-code",
            "redirect_uri": redirect,
        }
        response = httpx.post(f"{google.url}/token", data=form, trust_env=False)
        assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")


def test_sign_in_prints_and_logs_no_code_token_or_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with MockGoogle() as google:
        monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path))
        for name, value in google_env(google.url).items():
            monkeypatch.setenv(name, value)
        monkeypatch.setattr(signin, "PORT", 0)
        codes: list[str] = []

        def show(url: str) -> None:
            signin._show(url)
            codes.append(url)
            browse(url)

        original = signin.sign_in
        monkeypatch.setattr(signin, "sign_in", lambda *given, **named: original(*given, port=0, **named))
        assert signin.main(show) == 0
        saved = tokens.load(tmp_path)
        exchanged = google.requests("/token")
    assert saved and exchanged
    output = capfd.readouterr()
    everything = output.out + output.err + caplog.text
    for value in (saved.access_token, saved.refresh_token, "example-client-secret", "code_verifier", "code="):
        assert value not in everything


def test_every_published_sign_in_port_is_on_this_machine_only() -> None:
    for name in ("docs/google-setup.md", "integrations/google/client.py", "compose.test.yaml", "compose.yaml"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for found in re.findall(r"(\S*)8765:8765", text):
            assert found.endswith("127.0.0.1:"), (name, found)


def test_sign_in_writes_the_token_file(tmp_path: Path) -> None:
    shown: list[str] = []

    def show(url: str) -> None:
        shown.append(url)
        browse(url)

    with MockGoogle() as google:
        run(settings_for(tmp_path, env=google_env(google.url)), show)
        saved = tokens.load(tmp_path / "data")
        assert saved and saved.access_token in google.state.access and saved.refresh_token in google.state.refresh
    query = {key: values[0] for key, values in parse_qs(urlsplit(shown[0]).query).items()}
    assert query["scope"].split() == [CALENDAR_SCOPE, "https://www.googleapis.com/auth/gmail.metadata"]
    assert (query["response_type"], query["code_challenge_method"]) == ("code", "S256")
    assert urlsplit(query["redirect_uri"]).hostname == "127.0.0.1"
    assert len(query["code_challenge"]) == 43 and query["state"]
    assert "example-client-secret" not in shown[0]


def test_stray_requests_are_ignored(tmp_path: Path) -> None:
    statuses: list[int] = []

    def show(url: str) -> None:
        redirect = parse_qs(urlsplit(url).query)["redirect_uri"][0]

        def browser() -> None:
            statuses.append(visit(f"{redirect}/favicon.ico"))
            statuses.append(visit(f"{redirect}/?code=forged&state=wrong"))
            statuses.append(visit(url))

        threading.Thread(target=browser, daemon=True).start()

    with MockGoogle() as google:
        run(settings_for(tmp_path, env=google_env(google.url)), show)
        assert len(google.requests("/token")) == 1
    assert statuses[:2] == [404, 404]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"deny": True}, "did not grant access"),
        ({"grant": (CALENDAR_SCOPE,)}, "Both calendar and mail access are needed"),
        ({"grant": (CALENDAR_SCOPE, MAIL_SCOPE, "https://mail.google.com/")}, "granted more than"),
        ({"client_secret": "another"}, "check the Google client ID and secret"),
    ],
)
def test_a_sign_in_that_fails_writes_nothing(tmp_path: Path, change: dict[str, object], message: str) -> None:
    with MockGoogle() as google:
        for name, value in change.items():
            setattr(google.state, name, value)
        with pytest.raises(GoogleError, match=message):
            run(settings_for(tmp_path, env=google_env(google.url)))
    assert tokens.load(tmp_path / "data") is None


def test_google_offline_at_the_exchange(tmp_path: Path) -> None:
    with MockGoogle() as google:
        google.fault("/token", "drop")
        with pytest.raises(GoogleError, match="couldn't reach"):
            run(settings_for(tmp_path, env=google_env(google.url)))


def test_no_answer_in_time(tmp_path: Path) -> None:
    with MockGoogle() as google, pytest.raises(GoogleError, match="No answer came back"):
        run(settings_for(tmp_path, env=google_env(google.url)), lambda url: None, wait=0.3)


def test_a_port_in_use(tmp_path: Path) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        with pytest.raises(GoogleError, match="is in use"):
            asyncio.run(signin.sign_in(settings_for(tmp_path, env=google_env("")), print, port=port))


@pytest.mark.parametrize(("inside", "host"), [(False, "127.0.0.1"), (True, "0.0.0.0")])
def test_every_interface_only_in_a_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inside: bool, host: str
) -> None:
    """BS-08."""
    bound: list[str] = []

    def listener(address: tuple[str, int], state: str) -> None:
        bound.append(address[0])
        raise OSError("not bound in this test")

    monkeypatch.setattr(signin, "in_container", lambda: inside)
    monkeypatch.setattr(signin, "_Listener", listener)
    with pytest.raises(GoogleError):
        run(settings_for(tmp_path, env=google_env("")))
    assert bound == [host]


def test_missing_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path))
    for name in ("JARVIS_GOOGLE_CLIENT_ID", "JARVIS_GOOGLE_CLIENT_SECRET", "JARVIS_GOOGLE_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    assert signin.main() == 1
    assert "JARVIS_GOOGLE_CLIENT_ID is not set" in capsys.readouterr().err


def test_only_the_test_compose_file_points_at_the_mock() -> None:
    """R-200."""
    for name in (".env.example", "Dockerfile"):
        assert "JARVIS_GOOGLE_BASE_URL" not in (ROOT / name).read_text(encoding="utf-8"), name
    deployed = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))["services"]["jarvis"]
    # It may only be blanked there, which keeps a line in `.env` from setting it.
    assert not deployed.get("environment", {}).get("JARVIS_GOOGLE_BASE_URL")
    test = yaml.safe_load((ROOT / "compose.test.yaml").read_text(encoding="utf-8"))["services"]
    assert test["jarvis"]["environment"]["JARVIS_GOOGLE_BASE_URL"] == "http://mock-google:8080"
    assert "jarvis-test-data:/data" in test["jarvis"]["volumes"]  # never the real data volume
    assert test["mock-google"]["image"].startswith("python:3.13.18-slim-trixie")
    assert "ports" not in test["mock-google"]
