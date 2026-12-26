"""Mail against the mock Google: passed with a test service."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import pytest

from core.config import ROOT, Config
from tests.fakes.app import history, say
from tests.fakes.google_app import google_app

COMMAND = "read my unread mail"


def test_the_five_newest_and_the_total(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        for number in range(1, 8):
            google.state.add_mail(f"Sender {number} <s{number}@example.com>", f"Subject {number}")
        google.state.add_mail("Read <r@example.com>", "Already read", unread=False)
        result = say(client, COMMAND)
        assert (result["status"], result["action"]) == ("ok", "mail.unread")
        assert result["reply"].split("\n") == [
            "You have 7 unread emails in your inbox. The newest 5 are:",
            *(f"From Sender {number}: Subject {number}" for number in (7, 6, 5, 4, 3)),
        ]
        assert "BODY-TEXT" not in result["reply"]
        # R-113, R-204: only GETs, the label for the total, label ids and never a query, metadata only.
        requests = google.requests("/gmail/")
        assert {method for method, _, _ in requests} == {"GET"}
        assert requests[0][1].endswith("/labels/INBOX") or requests[1][1].endswith("/labels/INBOX")
        (listed,) = [query for _, path, query in requests if path.endswith("/messages")]
        assert listed == {"labelIds": ["INBOX", "UNREAD"], "maxResults": ["5"]}
        for query in [query for _, path, query in requests if "/messages/" in path]:
            assert query == {"format": ["metadata"], "metadataHeaders": ["From", "Subject"]}
        assert all("UNREAD" in mail["labelIds"] for mail in google.state.mails[:7])


def test_none_and_one(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        assert say(client, COMMAND)["reply"] == "You have no unread mail in your inbox."
        google.state.add_mail("a@example.com", "Hello")
        assert say(client, COMMAND)["reply"] == "You have 1 unread email in your inbox.\nFrom a@example.com: Hello"


def test_newest_first_by_date_whatever_the_list_order(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_mail("new@example.com", "new", received_ms=2000)
        google.state.add_mail("old@example.com", "old", received_ms=1000)
        assert say(client, COMMAND)["reply"].index("new@") < say(client, COMMAND)["reply"].index("old@")


def test_odd_mails(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_mail(None, None, received_ms=4)
        google.state.add_mail("=?utf-8?q?Andr=C3=A9?= <a@example.com>", "=?utf-8?b?Q2Fmw6k=?=", received_ms=3)
        google.state.add_mail("x@example.com", "s" * 5000, received_ms=2)
        google.state.add_mail('"Two\r\nLines" <y@example.com>', "=?nope?q?x?=", received_ms=1)
        lines = say(client, COMMAND)["reply"].split("\n")
        assert lines[1:3] == ["From an unknown sender: (no subject)", "From André: Café"]
        assert len(lines) == 5 and max(len(line) for line in lines) < 230


@pytest.mark.parametrize(
    "header", ["=?utf-8?b?a?=", "=?utf-8?b?a?= <a@example.com>", "=?nope?q?x?=", "=?utf-8?q?=ff?=", "(" * 3000]
)
def test_a_header_that_cannot_be_decoded_is_shown_as_it_is(tmp_path: Path, header: str) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_mail(header, header, received_ms=2)
        google.state.add_mail("b@example.com", "fine", received_ms=1)
        result = say(client, COMMAND)
        assert result["status"] == "ok"
        assert result["reply"].endswith("From b@example.com: fine")


def test_html_and_control_text_from_outside_is_only_text(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_mail("<script>x</script> <a@example.com>", '<img src=x onerror="alert(1)">\r\nyes')
        response = client.post("/api/command", json={"text": COMMAND})
        assert response.headers["content-type"] == "application/json"
        assert response.json()["reply"].split("\n")[1].endswith(': <img src=x onerror="alert(1)"> yes')
    # The page must go on showing replies as text.
    for path in (ROOT / "web" / "src").rglob("*.ts*"):
        assert not re.search(r"innerHTML|insertAdjacentHTML", path.read_text(encoding="utf-8")), path.name


def test_missing_payload_and_date(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_mail("a@example.com", "s")
        google.state.mails[0]["payload"] = {"headers": [None, {"name": 3}]}
        google.state.mails[0]["internalDate"] = "not a number"
        assert say(client, COMMAND)["reply"].endswith("From an unknown sender: (no subject)")


def test_a_message_deleted_after_it_was_listed(tmp_path: Path) -> None:
    with google_app(tmp_path) as (client, google):
        google.state.add_mail("stays@example.com", "stays")
        gone = google.state.add_mail("gone@example.com", "gone")
        google.fault(f"/messages/{gone}", "gone")
        assert say(client, COMMAND)["reply"].split("\n")[1:] == ["From stays@example.com: stays"]


@pytest.mark.parametrize("match", ["/labels/INBOX", "/users/me/messages", "/messages/m"])
@pytest.mark.parametrize(
    ("kind", "reply"),
    [
        ("500", "Google has a problem right now (error 500)."),
        ("html", "Google sent an answer I couldn't read."),
        ("empty", "Google sent an answer I couldn't read."),
        ("half", "I couldn't reach Google."),
        ("slow", "Google is not responding."),
    ],
)
def test_bad_answers(tmp_path: Path, match: str, kind: str, reply: str) -> None:
    with google_app(tmp_path, config=Config(outbound_timeout_s=1.0)) as (client, google):
        google.state.add_mail("a@example.com", "s")
        google.fault(match, kind)
        result = say(client, COMMAND)
        if match == "/users/me/messages" and kind == "empty":  # Gmail leaves `messages` out when there are none
            assert result["status"] == "ok"
        else:
            assert (result["status"], result["reply"]) == ("error", reply)


@pytest.mark.parametrize("section", [{"max_listed": 0}, {"max_listed": "5"}, {"max_listed": 100}])
def test_bad_settings(tmp_path: Path, section: dict[str, Any]) -> None:
    with google_app(tmp_path, config=Config(skills={"mail": section})) as (client, _):
        assert say(client, COMMAND)["reply"].startswith("mail is not set up: ")


def test_outside_text_is_only_read_out_and_never_kept(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """R-136, R-151, R-152."""
    caplog.set_level(logging.DEBUG)
    with google_app(tmp_path) as (client, google):
        google.state.add_mail("marker-sender <m@example.com>", "note marker-subject")
        assert "note marker-subject" in say(client, COMMAND)["reply"]
        assert say(client, "read my notes")["reply"] == "You have no notes."  # the subject ran nothing
        google.fault("GET /gmail", "500")
        say(client, COMMAND)
        kept = str(history(client))
        assert "marker-" not in kept
        assert {row["result"] for row in history(client) if row["action"] == "mail.unread"} == {"Read unread mail."}
        assert not (tmp_path / "data" / "audio").exists()
    assert "marker-" not in caplog.text and "access-" not in caplog.text
