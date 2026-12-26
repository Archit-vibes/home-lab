"""Tokens, refresh and sign-in failures against the mock Google: passed with a test service."""

from __future__ import annotations

import json
import logging
import os
import stat
from datetime import timedelta
from pathlib import Path

import pytest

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
