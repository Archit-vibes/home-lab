"""Tokens, refresh and sign-in failures against the mock Google: passed with a test service."""

from __future__ import annotations

import json
import logging
import os
import stat
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from core.config import ROOT
from integrations.google import client as google_client
from integrations.google import tokens
from tests.fakes.app import FRIDAY, FakeClock, say, settings_for
from tests.fakes.google_app import google_app, google_env, write_token
from tests.fakes.google_server import MockGoogle

COMMAND = "read my unread mail"
NOTHING = "You have no unread mail in your inbox."


def refreshes(google: MockGoogle) -> int:
    return len(google.requests("/token"))


def test_the_test_service_replaces_scheme_and_host_only(tmp_path: Path) -> None:
    real = settings_for(tmp_path, env={})
    mock = settings_for(tmp_path, env=google_env("http://mock-google:8080"))
    for url, moved in [
        (google_client.TOKEN_URL, "http://mock-google:8080/token"),
        (google_client.AUTH_URL, "http://mock-google:8080/o/oauth2/v2/auth"),
        (google_client.CALENDAR_URL, "http://mock-google:8080/calendar/v3"),
        (google_client.GMAIL_URL, "http://mock-google:8080/gmail/v1/users/me"),
    ]:
        assert google_client.google_url(real, url) == url
        assert url.startswith("https://") and ".google" in url
        assert google_client.google_url(mock, url) == moved


@pytest.mark.parametrize(
    "base",
    [
        "https://evil.example.com",
        "http://10.0.0.5:8080",
        "http://3232235777",
        "http://127.0.0.1.example.com",
        "http://127.0.0.1@example.com",
        "http://mock-google:pass@example.com",
        "ftp://127.0.0.1",
        "127.0.0.1:8080",
    ],
)
def test_an_outside_host_cannot_be_the_test_service(tmp_path: Path, base: str) -> None:
    """A line in `.env` must not send the secret or the tokens elsewhere."""
    settings = settings_for(tmp_path, env=google_env(base))
    with pytest.raises(google_client.GoogleError, match="local test service only"):
        google_client.google_url(settings, google_client.TOKEN_URL)


def test_an_outside_test_service_gets_no_request(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        client.app.state.settings.env["JARVIS_GOOGLE_BASE_URL"] = "https://evil.example.com"  # type: ignore[attr-defined]
        assert "local test service only" in say(client, COMMAND)["reply"]
        assert not google.requests()


@pytest.mark.parametrize("state", ["revoke", "secret"])
def test_no_retry_loop(tmp_path: Path, state: str) -> None:
    """invalid_grant and invalid_client: one token request for each command, and no more calls after it."""
    with google_app(tmp_path) as (client, google):
        if state == "revoke":
            google.state.revoke()
        else:
            google.state.expire()
            google.state.client_secret = "another"
        for count in (1, 2):
            assert say(client, COMMAND)["status"] == "error"
            assert refreshes(google) == count
            assert len(google.requests("/labels/")) == count


def test_a_token_with_hardly_any_life_is_not_refreshed_in_a_loop(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.expires_in = 1
        google.state.expire()
        assert say(client, COMMAND)["reply"] == NOTHING
        assert refreshes(google) <= 3  # at most one for each call the command makes


def test_no_token_or_secret_reaches_the_database(tmp_path: Path) -> None:
    clock = FakeClock()
    with google_app(tmp_path, clock=clock) as (client, google):
        clock.advance(3600)
        assert say(client, COMMAND)["reply"] == NOTHING
        held = [*google.state.access, *google.state.refresh, google.state.client_secret]
    files = list((tmp_path / "data").glob("jarvis.db*"))
    assert files
    for path in files:
        data = path.read_bytes()
        assert not [value for value in held if value.encode() in data], path.name


def test_the_token_file_stays_out_of_git_and_the_image() -> None:
    for path in ("data/google_token.json", "google_token.json", "core/google_token.json"):
        assert subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT, check=False).returncode == 0, path
    assert "**/*[Tt][Oo][Kk][Ee][Nn]*.[Jj][Ss][Oo][Nn]" in (ROOT / ".dockerignore").read_text(encoding="utf-8")


def test_an_expired_token_is_refreshed_before_the_call(tmp_path: Path) -> None:
    """R-130, AC-08."""
    clock = FakeClock()
    with google_app(tmp_path, clock=clock) as (client, google):
        clock.advance(3600)
        assert say(client, COMMAND)["reply"] == NOTHING
        assert refreshes(google) == 1
        saved = tokens.load(tmp_path / "data")
        assert saved and saved.access_token in google.state.access
        assert not saved.expired(clock.utcnow())
        assert say(client, COMMAND)["reply"] == NOTHING
        assert refreshes(google) == 1


def test_a_refused_token_is_refreshed_once_and_the_call_retried(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.expire()
        assert say(client, COMMAND)["reply"] == NOTHING
        assert refreshes(google) == 1  # the two calls made at once share one new token


def test_a_token_refused_twice_is_given_up(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.expire()
        google.state.issue = lambda: ("never-accepted", "unused")  # type: ignore[method-assign]
        reply = say(client, COMMAND)["reply"]
        assert reply == "Google sign-in failed. To sign in again, run python -m integrations.google.signin"
        assert refreshes(google) == 1
        assert len(google.requests("/labels/")) == 2


def test_a_revoked_sign_in_asks_for_a_new_one(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.revoke()
        result = say(client, COMMAND)
        assert result["status"] == "error"
        assert result["reply"] == "Sign in to Google again: run python -m integrations.google.signin"


def test_in_the_container_the_reply_gives_the_compose_command(monkeypatch: pytest.MonkeyPatch) -> None:
    """BS-08."""
    monkeypatch.setattr(google_client, "in_container", lambda: True)
    assert google_client.sign_in_command() == (
        "docker compose run --rm -p 127.0.0.1:8765:8765 jarvis python -m integrations.google.signin"
    )


def test_a_wrong_client_secret_says_sign_in_failed(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """R-129, AC-08: one try, and the value is not logged."""
    caplog.set_level(logging.DEBUG)
    clock = FakeClock()
    with MockGoogle() as google:
        google.state.client_secret = "another"
        write_token(tmp_path / "data", google, FRIDAY - timedelta(hours=2))
        with google_app(tmp_path, signed_in=False, clock=clock) as (client, _):
            client.app.state.settings.env.update(google_env(google.url, "marker-wrong-value"))  # type: ignore[attr-defined]
            result = say(client, COMMAND)
        assert result["reply"] == "Google sign-in failed: check the Google client ID and secret in .env."
        assert refreshes(google) == 1
    assert "marker-wrong-value" not in caplog.text


@pytest.mark.parametrize(
    ("kind", "reply"),
    [
        ("500", "Google has a problem right now (error 500)."),
        ("html", "Google sent an answer I couldn't read."),
        ("empty", "Google sent an answer I couldn't read."),
        ("drop", "I couldn't reach Google."),
    ],
)
def test_a_refresh_that_fails_keeps_the_sign_in(tmp_path: Path, kind: str, reply: str) -> None:
    clock = FakeClock()
    with google_app(tmp_path, clock=clock) as (client, google):
        before = tokens.load(tmp_path / "data")
        clock.advance(3600)
        google.fault("/token", kind, times=1)
        assert say(client, COMMAND)["reply"] == reply
        assert tokens.load(tmp_path / "data") == before
        assert say(client, COMMAND)["reply"] == NOTHING


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"\xff\xfe",
        b'{"access_token": "a"}',
        b'{"access_token": "", "refresh_token": "r", "expires_at": "2027-01-01T00:00:00+00:00"}',
        b'{"access_token": "a", "refresh_token": "r", "expires_at": "2027-01-01T00:00:00"}',
        b'{"access_token": "a", "refresh_token": "r", "expires_at": 5}',
    ],
)
def test_a_damaged_token_file_means_sign_in(tmp_path: Path, content: bytes) -> None:
    with google_app(tmp_path, signed_in=False) as (client, _):
        (tmp_path / "data" / tokens.FILE_NAME).write_bytes(content)
        assert say(client, COMMAND)["reply"].startswith("Google is not signed in yet: run ")


def test_the_token_file(tmp_path: Path) -> None:
    saved = tokens.Tokens("a", "r", tokens.expiry(FRIDAY, 3600))
    tokens.save(tmp_path, saved)
    tokens.save(tmp_path, saved)
    assert tokens.load(tmp_path) == saved
    assert [path.name for path in tmp_path.iterdir()] == ["google_token.json"]
    assert set(json.loads((tmp_path / "google_token.json").read_text(encoding="utf-8"))) == {
        "access_token",
        "refresh_token",
        "expires_at",
    }
    if os.name != "nt":  # Windows has no such modes
        assert stat.S_IMODE((tmp_path / "google_token.json").stat().st_mode) == 0o600
