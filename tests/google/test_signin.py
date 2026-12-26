"""The sign-in command against the mock Google: passed with a test service."""

from __future__ import annotations

import asyncio
import socket
import threading
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from core.config import ROOT, Settings
from integrations.google import signin, tokens
from integrations.google.client import GoogleError
from tests.fakes.app import settings_for
from tests.fakes.google_app import google_env
from tests.fakes.google_server import CALENDAR_SCOPE, MockGoogle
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
    for name in ("compose.yaml", ".env.example", "Dockerfile"):
        assert "JARVIS_GOOGLE_BASE_URL" not in (ROOT / name).read_text(encoding="utf-8"), name
    test = yaml.safe_load((ROOT / "compose.test.yaml").read_text(encoding="utf-8"))["services"]
    assert test["jarvis"]["environment"]["JARVIS_GOOGLE_BASE_URL"] == "http://mock-google:8080"
    assert "jarvis-test-data:/data" in test["jarvis"]["volumes"]  # never the real data volume
    assert test["mock-google"]["image"].startswith("python:3.13.18-slim-trixie")
    assert "ports" not in test["mock-google"]
