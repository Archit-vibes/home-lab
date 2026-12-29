"""The briefing against the mock Google: passed with a test service."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.fakes.app import FakeClock, history, running, say
from tests.fakes.google_app import google_app
from tests.fakes.google_server import Fault

DUE = "/api/skills/briefing/due"
# Tuesday 29 December 2026, 09:00 in Asia/Kolkata.
MORNING = datetime(2026, 12, 29, 3, 30, tzinfo=UTC)


def due(client: TestClient) -> Any:
    response = client.post(DUE)
    assert response.status_code == 200, response.text
    return response.json()["text"]


def test_counts_only_once_a_day_also_after_a_restart(tmp_path: Path) -> None:
    clock = FakeClock(MORNING)
    with google_app(tmp_path, clock=clock) as (client, google):
        google.state.add_event("Secret one", "2026-12-29T08:00:00+05:30")
        google.state.add_event("Secret two", "2026-12-29T11:00:00+05:30")
        for number in range(4):
            google.state.add_mail("who@example.com", f"Secret subject {number}")
        assert due(client) == (
            "Good morning. It's Tuesday, 29 December. You have 2 events today, the first at 11 am. "
            "You have 4 unread emails."
        )
        assert due(client) is None
    with running(tmp_path, clock) as client:
        assert due(client) is None
        clock.advance(24 * 3600)
        assert due(client) is not None


def test_google_down_says_the_rest(tmp_path: Path) -> None:
    with google_app(tmp_path, clock=FakeClock(MORNING)) as (client, google):
        google.state.faults.append(Fault("", "500"))
        assert say(client, "morning briefing")["reply"] == (
            "Good morning. It's Tuesday, 29 December. I couldn't check your calendar or email: Google did not answer."
        )
        assert history(client)[0]["result"] == "Briefing."


def test_not_signed_in_and_outside_the_morning(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 12, 29, 9, 30, tzinfo=UTC))  # 15:00
    with running(tmp_path, clock) as client:
        assert due(client) is None
        assert "Google is not signed in" in say(client, "give me my briefing")["reply"]


def test_unlocking_does_not_wait_for_it(tmp_path: Path) -> None:
    with google_app(tmp_path, clock=FakeClock(MORNING)) as (_, google):
        # Unlocked by the helper: the unlock made no call to Google.
        assert not google.requests("/calendar")
