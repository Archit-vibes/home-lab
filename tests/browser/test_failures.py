"""What a person sees when something goes wrong, and that they can carry on afterwards."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from tests.browser.site import RECONNECT_MS, OpenPerson, Person, Site

LOST = "Can't reach Jarvis. Reconnecting..."
HTML = "'); DROP TABLE notes;-- <img src=x onerror=alert(1)><script>alert(2)</script>"


@pytest.mark.parametrize("crash", [True, False])
def test_server_stopped_and_started_again(person: Person, crash: bool) -> None:
    person.say("note before")
    person.box.fill("note typed meanwhile")
    if crash:
        person.site.kill()
    else:
        person.site.stop()
    expect(person.status).to_have_text(LOST)
    expect(person.send).to_be_disabled()
    person.box.press("Enter")
    expect(person.box).to_have_value("note typed meanwhile")
    expect(person.replies).to_have_count(1)

    person.site.start()
    person.connected(RECONNECT_MS)
    assert person.saved_notes() == ["before"]  # nothing was sent behind the person's back
    person.press(person.send)
    expect(person.reply()).to_have_text("Noted.")
    assert person.saved_notes() == ["before", "typed meanwhile"]


def test_server_dies_during_a_command(person: Person) -> None:
    person.submit("wait for the signal")
    expect(person.reply()).to_have_text("...")
    person.site.kill()
    expect(person.reply()).to_have_text("The connection was lost before a reply. This may or may not have run.")
    person.site.start()
    person.connected(RECONNECT_MS)
    assert person.say("note after") == "Noted."


def test_a_slow_command_does_not_hold_up_the_next(person: Person) -> None:
    person.submit("wait for the signal")
    expect(person.reply()).to_have_text("...")
    person.submit("note meanwhile")
    expect(person.reply(1)).to_have_text("Noted.")
    expect(person.reply(0)).to_have_text("...")
    (person.site.data / "signal").touch()
    expect(person.reply(0)).to_have_text("Signal seen.")


def test_notes_screen_without_a_server(person: Person) -> None:
    person.say("note abc")
    person.site.kill()
    person.go("Notes")
    expect(person.page.get_by_role("alert")).to_have_text("Can't reach Jarvis.")
    person.site.start()
    person.go("Home")
    person.connected(RECONNECT_MS)
    person.go("Notes")
    expect(person.notes.locator("p")).to_have_text(["abc"])


def test_unusable_database(site: Site, new_person: OpenPerson) -> None:
    """The page still loads and says that Jarvis is not working."""
    site.data.write_text("a file where the data folder should be", encoding="utf-8")
    site.start()
    person = new_person()
    person.open()
    expect(person.status).to_have_text(LOST)
    expect(person.send).to_be_disabled()
    person.go("Notes")
    expect(person.page.get_by_role("alert")).to_be_visible()


def test_failing_skills(person: Person) -> None:
    """Plain words, no inner details, and the next command works."""
    assert person.say("crash the lab") == "Something went wrong with the lab skill."
    assert person.say("refuse the order") == "The lab is closed today."
    assert person.say("look in the attic") == "attic is not set up yet: JARVIS_ATTIC_KEY missing."
    assert person.say("note still here") == "Noted."


def test_html_is_shown_as_text(person: Person) -> None:
    """R-023. The `new_person` fixture fails the test if an alert opens."""
    assert person.say(f"note {HTML}") == "Noted."
    assert person.say("read my last note") == f"Your last note: {HTML}"
    person.say(HTML)
    expect(person.replies.last).to_contain_text(HTML)
    person.go("Notes")
    expect(person.notes.locator("p")).to_have_text([HTML])
    expect(person.page.locator("img, main script")).to_have_count(0)


def test_longest_allowed_input(person: Person) -> None:
    text = "a" * 1995
    assert person.say(f"note {text}") == "Noted."
    assert person.saved_notes() == [text]


@pytest.mark.parametrize("length", [2001, 13_100, 100_000])
def test_too_long_input(person: Person, length: int) -> None:
    """The command gets its answer whatever its length; nothing is saved and the next one works."""
    person.submit("note " + "a" * (length - 5))
    expect(person.replies.first.locator("p").last).to_have_text(re.compile("^That is too (long|large)"))
    expect(person.replies).to_have_count(1)
    assert person.say("note short") == "Noted."
    assert person.saved_notes() == ["short"]
