"""Several Google accounts and their page, against the mock Google: passed with a test service."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest

from integrations.google import signin, tokens
from integrations.google.accounts import Account, find, load_blocking
from integrations.google.client import Google, GoogleError
from tests.fakes.app import ORIGIN, FakeClock, history, running, say, settings_for
from tests.fakes.google_app import google_env, write_token
from tests.fakes.google_server import MockGoogle, State
from tests.fakes.google_signin import browse

PAGE = "/api/skills/google/accounts"
SECRET = "example-college-secret"
MONDAY = "on monday at 5 pm"


def post(client: Any, path: str, body: Any = None) -> Any:
    return client.post(path, json=body, headers={"Origin": ORIGIN})


def patch(client: Any, path: str, body: Any) -> Any:
    return client.patch(path, json=body, headers={"Origin": ORIGIN})


def new_account(client: Any, name: str, client_id: str, also: list[str]) -> Any:
    body = {"name": name, "also": also, "client_id": client_id, "client_secret": SECRET}
    return post(client, PAGE, body)


def sign_in_from_page(client: Any, slot: str) -> Any:
    """Press the button, agree at the mock, and let the browser come back without the session cookie."""
    url = post(client, f"{PAGE}/{slot}/signin").json()["url"]
    back = httpx.get(url, trust_env=False).headers["location"]
    parts = urlsplit(back)
    assert parts.path == "/api/skills/google/callback"
    cookies = dict(client.cookies)
    client.cookies.clear()
    answer = client.get(f"{parts.path}?{parts.query}")
    again = client.get(f"{parts.path}?{parts.query}")
    client.cookies.update(cookies)
    assert again.status_code == 400  # a state works once
    return answer


@contextmanager
def two_accounts(tmp_path: Path) -> Iterator[tuple[Any, MockGoogle, State, str]]:
    """The `.env` account as an earlier install left it, and "college" added on the page and signed in there."""
    clock = FakeClock()
    with MockGoogle() as google:
        college = google.state.add_account("college-client-id", "college@example.com")
        college.client_secret = SECRET
        write_token(tmp_path / "data", google, clock.utcnow())
        with running(tmp_path, clock, env=google_env(google.url)) as client:
            added = new_account(client, "College", "college-client-id", ["second", "collage"])
            assert added.status_code == 200, added.text
            slot = added.json()["id"]
            assert sign_in_from_page(client, slot).status_code == 200
            yield client, google, college, slot


def saved(state: State) -> list[str]:
    return [event["summary"] for event in state.events["primary"].values()]


def add(client: Any, command: str) -> str:
    """Ask, tap yes, and return the question."""
    asked = say(client, command)
    assert asked["status"] == "confirm", asked
    done = post(client, "/api/confirm", {"id": asked["confirm"]["id"], "answer": "yes"}).json()
    assert done["status"] == "ok", done
    return str(asked["reply"])


def test_an_event_goes_to_the_account_the_question_named(tmp_path: Path) -> None:
    with two_accounts(tmp_path) as (client, google, college, _):
        assert "“main” account" in add(client, f"add dentist {MONDAY}")
        assert "“college” account" in add(client, f"add exam {MONDAY} to college")
        assert "“college” account" in add(client, f"add viva to my second account {MONDAY}")
        # "to" in a title, on the default account and on a named one
        assert "“talk to mum”" in add(client, f"add talk to mum {MONDAY}")
        add(client, f"add talk to dad to college {MONDAY}")
        assert saved(google.state) == ["dentist", "talk to mum"]
        assert saved(college) == ["exam", "viva", "talk to dad"]


def test_an_unknown_account_writes_nothing(tmp_path: Path) -> None:
    with two_accounts(tmp_path) as (client, google, college, _):
        refused = say(client, f"add exam {MONDAY} to office")
        assert refused["status"] == "error"
        assert "I know main and college." in refused["reply"]
        assert "I know main and college." in say(client, "read my office mail")["reply"]
        assert not saved(google.state) and not saved(college)
        assert all("office" not in str(row) for row in history(client))


def test_reading_one_or_all_and_one_failing(tmp_path: Path) -> None:
    with two_accounts(tmp_path) as (client, google, college, slot):
        google.state.add_mail("A <a@example.com>", "At home")
        college.add_mail("B <b@example.com>", "At college")
        assert "At college" not in say(client, "read my unread mail")["reply"]
        assert "At college" in say(client, "read my college mail")["reply"]
        college.add_event("Lecture", "2027-01-01T15:00:00+05:30")
        assert "Lecture" in say(client, "what's on my college calendar today")["reply"]
        both = say(client, "read all my mail")["reply"]
        assert "your main inbox" in both and "your college inbox" in both
        college.revoke()
        both = say(client, "read all my mail")
        assert both["status"] == "ok" and "At home" in both["reply"]
        assert "For college: Sign in to Google again" in both["reply"]
        assert both["reply"].split("For college:")[1].strip().endswith("signin college")
        # The default moves; a command that names none follows it.
        assert patch(client, f"{PAGE}/{slot}", {"default": True}).status_code == 200
        assert "college" in say(client, "read my unread mail")["reply"]


def test_the_page_never_returns_or_logs_a_secret(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="jarvis")
    with two_accounts(tmp_path) as (client, _, _, slot):
        kept = tokens.load(tmp_path / "data", f"google_token_{slot}.json")
        assert kept is not None
        answers = [
            client.get(PAGE),
            patch(client, f"{PAGE}/{slot}", {"also": ["second"]}),
            post(client, f"{PAGE}/{slot}/signin"),
            new_account(client, "college", "x", []),  # refused
            post(client, PAGE, {"name": "office", "client_secret": SECRET}),  # not the body asked for
        ]
        private = (SECRET, kept.access_token, kept.refresh_token, "example.com")
        for answer in answers:
            assert not any(word in answer.text for word in private), answer.url
        assert not any(word in caplog.text for word in (*private, "college-client-id", "very-private"))
        assert SECRET.encode() not in (tmp_path / "data" / "jarvis.db").read_bytes()
        assert [item["name"] for item in answers[0].json()["items"]] == ["main", "college"]
        assert client.delete(f"{PAGE}/{slot}", headers={"Origin": ORIGIN}).status_code == 200
        assert not list((tmp_path / "data").glob(f"google_*{slot}*"))


def test_a_skill_that_names_no_account_gets_the_default(tmp_path: Path) -> None:
    with two_accounts(tmp_path) as (client, _, _, slot):
        settings = client.app.state.settings

        def chosen() -> str:
            account = Google(None, settings, FakeClock()).account  # type: ignore[arg-type]
            return account.name if account else ""

        assert chosen() == "main"
        assert patch(client, f"{PAGE}/{slot}", {"default": True}).status_code == 200
        assert chosen() == "college"


def test_the_page_refuses_names_and_places_that_would_mix_things_up(tmp_path: Path) -> None:
    with two_accounts(tmp_path) as (client, _, _, slot):
        for name in ("second", "main", "all", "friday", "calendar", "jarvis"):
            assert new_account(client, name, "third-client-id", []).status_code == 400, name
        assert new_account(client, "third", "college-client-id", []).status_code == 400
        elsewhere = "https://jarvis.example.ts.net"
        refused = client.post(f"{PAGE}/{slot}/signin", headers={"Origin": elsewhere})
        assert refused.status_code in (400, 403)
        client.cookies.clear()
        assert client.get(PAGE).status_code == 401
        assert client.get("/api/skills/google/callback?state=guess&code=x").status_code == 400


def test_an_install_with_no_accounts_page_use_is_as_before(tmp_path: Path) -> None:
    clock = FakeClock()
    with MockGoogle() as google:
        write_token(tmp_path / "data", google, clock.utcnow())
        with running(tmp_path, clock, env=google_env(google.url)) as client:
            assert "to your main calendar?" in add(client, f"add talk to mum {MONDAY}")
            assert say(client, "read my unread mail")["reply"] == "You have no unread mail in your inbox."
        assert saved(google.state) == ["talk to mum"]


def test_the_command_keeps_accounts_apart(tmp_path: Path) -> None:
    with two_accounts(tmp_path) as (_, google, college, _):
        settings = settings_for(tmp_path, env=google_env(google.url))
        assert [one.name for one in load_blocking(settings)] == ["main", "college"]

        def sign_in(name: str) -> str:
            return asyncio.run(signin.sign_in(settings, browse, name=name, port=0, wait_seconds=20))

        assert "college@example.com" in sign_in("college")
        college.email = "home@example.com"  # the wrong account chosen in the browser
        with pytest.raises(GoogleError, match="already signed in as “main”"):
            sign_in("college")
        college.email = "other@example.com"
        with pytest.raises(GoogleError, match="was signed in with another Google account"):
            sign_in("college")
        with pytest.raises(GoogleError, match="no account called wrk"):
            sign_in("wrk")


def test_a_heard_name_counts_only_when_it_is_clearly_one() -> None:
    found = [
        Account("a", "sunnyotter"),
        Account("b", "bluefox", ("blue fogs",), False),
        Account("c", "work", ("second",), False),
    ]

    def meant(said: str) -> str | None:
        account = find(found, said)
        return account.name if account else None

    assert meant("sunny yotter") == "sunnyotter"
    assert meant("Blue fogs") == "bluefox"
    assert meant("my second account") == "work"
    assert meant("my calendar") == "sunnyotter"
    assert meant("main") == "sunnyotter"
    assert meant("otter") is None
    assert meant("word") is None
