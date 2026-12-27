"""TF-11 and TF-12: a question the page never showed, and what a lost connection says."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

import pytest
from playwright.sync_api import WebSocketRoute, expect

from core.pipeline import NOT_SHOWN
from tests.browser.site import RECONNECT_MS, OpenPerson, Person, Site

ASK = "launch the rocket"
ASK_AGAIN = "The connection was lost, so the question was dropped. Ask again if you still want it."
UNREACHABLE = "Can't reach Jarvis. Reconnecting..."


@dataclass
class Wire:
    """The page's socket, with what the server sends passed on, lost or held back. The page's own gets through."""

    mode: Literal["pass", "lose", "hold"] = "pass"
    kept: list[str | bytes] = field(default_factory=list)  # lost or held
    page: WebSocketRoute | None = None

    def route(self, page: WebSocketRoute) -> None:
        self.page = page
        page.connect_to_server().on_message(self.from_server)

    def from_server(self, message: str | bytes) -> None:
        if self.mode != "pass":
            self.kept.append(message)
        elif self.page:
            self.page.send(message)

    def release(self) -> None:
        assert self.page
        self.mode = "pass"
        for message in self.kept:
            self.page.send(message)
        self.kept.clear()


def wait_for_server(person: Person, wire: Wire, messages: int) -> None:
    deadline = time.monotonic() + 10
    while len(wire.kept) < messages:
        assert time.monotonic() < deadline, wire.kept
        person.page.wait_for_timeout(20)  # lets the route run


def opened(site: Site, new_person: OpenPerson) -> tuple[Person, Wire]:
    site.start()
    person, wire = new_person(), Wire()
    person.page.route_web_socket("**/api/ws", wire.route)
    person.open()
    person.connected()
    return person, wire


def launches(person: Person) -> str:
    return person.say("count the launches").removeprefix("Launches so far: ")


def test_a_yes_to_a_question_that_was_lost_runs_nothing(site: Site, new_person: OpenPerson) -> None:
    person, wire = opened(site, new_person)
    wire.mode = "lose"
    person.submit(ASK)
    wait_for_server(person, wire, 1)
    wire.mode = "pass"
    expect(person.reply()).to_have_text("...")  # the question never came
    assert person.say("yes") == NOT_SHOWN
    assert launches(person) == "0"


def test_a_yes_typed_while_the_question_is_held_back_runs_nothing(site: Site, new_person: OpenPerson) -> None:
    person, wire = opened(site, new_person)
    wire.mode = "hold"
    person.submit(ASK)
    wait_for_server(person, wire, 1)
    person.submit("yes")
    wait_for_server(person, wire, 2)
    wire.release()
    expect(person.reply(-2)).to_have_text("Launch the rocket?")
    expect(person.reply()).to_have_text(NOT_SHOWN)
    expect(person.question).to_have_count(0)
    assert launches(person) == "0"


def test_a_shown_question_is_still_answered_by_a_typed_yes(site: Site, new_person: OpenPerson) -> None:
    person, _ = opened(site, new_person)
    assert person.say(ASK) == "Launch the rocket?"
    assert person.say("yes") == "Launched."


@pytest.mark.parametrize("second", ["lost", "full"])
def test_a_second_loss_is_shown_after_a_dropped_question(site: Site, new_person: OpenPerson, second: str) -> None:
    person, wire = opened(site, new_person)
    person.say(ASK)
    person.site.kill()
    expect(person.status).to_have_text(UNREACHABLE)
    person.site.start()
    expect(person.status).to_have_text(ASK_AGAIN, timeout=RECONNECT_MS)
    if second == "lost":
        person.site.kill()
        expect(person.status).to_have_text(UNREACHABLE)
        person.site.start()
    else:
        assert wire.page
        wire.page.close(code=1013, reason="full")
        expect(person.status).to_have_text("Jarvis is busy. Trying again in 10 seconds.")
    expect(person.send).to_be_enabled(timeout=RECONNECT_MS)
    expect(person.status).to_have_text(ASK_AGAIN)  # still to be asked again: nothing has been sent since
    person.say("count the launches")
    expect(person.status).to_have_text("")
