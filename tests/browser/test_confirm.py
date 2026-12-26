"""Yes and No (R-012, D-008), with a test skill, because no shipped skill asks yet."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.browser.site import OpenPerson, Person

ASK = "launch the rocket"
CANCELLED = "Cancelled. Nothing was done."


def ask(person: Person) -> None:
    assert person.say(ASK) == "Launch the rocket?"
    expect(person.question).to_be_visible()


def launches(person: Person) -> str:
    return person.say("count the launches").removeprefix("Launches so far: ")


@pytest.mark.parametrize("tapped", [True, False])
def test_yes_runs_it_once(person: Person, tapped: bool) -> None:
    ask(person)
    assert launches(person) == "0"
    ask(person)
    if tapped:
        person.press(person.button("Yes"))
        expect(person.reply()).to_have_text("Launched.")
        expect(person.replies.last).to_contain_text("Yes")
    else:
        assert person.say("Yes") == "Launched."
    expect(person.question).to_have_count(0)
    assert person.say("yes") == "There is nothing to confirm."
    assert launches(person) == "1"


@pytest.mark.parametrize("tapped", [True, False])
def test_no_runs_nothing(person: Person, tapped: bool) -> None:
    ask(person)
    if tapped:
        person.press(person.button("No"))
        expect(person.reply()).to_have_text(CANCELLED)
    else:
        assert person.say("no") == CANCELLED
    expect(person.question).to_have_count(0)
    assert launches(person) == "0"


def test_double_tap_on_yes_runs_it_once(person: Person) -> None:
    ask(person)
    person.button("Yes").evaluate("button => { button.click(); button.click(); }")
    expect(person.question).to_have_count(0)
    expect(person.replies.filter(has_text="Launched.")).to_have_count(1)
    assert launches(person) == "1"


def test_another_command_cancels_the_question(person: Person) -> None:
    ask(person)
    assert person.say("Jarvis, note abc") == "Noted."
    expect(person.question).to_have_count(0)
    assert person.say("yes") == "There is nothing to confirm."
    assert launches(person) == "0"


def test_a_second_question_replaces_the_first(person: Person) -> None:
    ask(person)
    assert person.say("land the capsule") == "Are you sure?"
    expect(person.question).to_have_count(1)
    person.press(person.button("Yes"))
    expect(person.reply()).to_have_text("Landed.")
    assert launches(person) == "0"


def test_the_buttons_go_after_a_minute(person: Person) -> None:
    person.page.clock.install()
    ask(person)
    person.page.clock.run_for(55_000)
    expect(person.question).to_be_visible()
    person.page.clock.run_for(10_000)
    expect(person.question).to_have_count(0)


def test_a_phone_with_a_wrong_clock_can_still_answer(new_person: OpenPerson, person: Person) -> None:
    late = new_person()
    late.page.clock.install(time="2040-01-01T00:00:00Z")
    late.open()
    late.connected()
    ask(late)
    late.press(late.button("Yes"))
    expect(late.reply()).to_have_text("Launched.")


def test_the_question_survives_another_screen(person: Person) -> None:
    ask(person)
    person.go("Notes")
    expect(person.question).to_have_count(0)
    person.go("Home")
    person.press(person.button("Yes"))
    expect(person.reply()).to_have_text("Launched.")


def test_answered_in_another_window(person: Person, new_person: OpenPerson) -> None:
    """The same question can't be answered twice, and the late window says so."""
    ask(person)
    other = new_person()
    other.open()
    other.connected()
    assert other.say("yes") == "Launched."
    person.press(person.button("Yes"))
    expect(person.reply()).to_have_text("That question has expired.")
    assert launches(person) == "1"


def test_yes_after_a_reload(person: Person) -> None:
    ask(person)
    person.page.reload()
    person.connected()
    assert person.say("yes") == "Launched."


def test_a_question_does_not_outlive_the_server(person: Person) -> None:
    ask(person)
    person.site.kill()
    expect(person.button("Yes")).to_be_disabled()
    person.site.start()
    person.page.reload()
    person.connected()
    assert person.say("yes") == "There is nothing to confirm."
    assert launches(person) == "0"
