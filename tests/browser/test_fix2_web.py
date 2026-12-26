"""TF-05 to TF-07: the reply list after sending, its numbers, and short screens. BS-34: a server that closes 1011."""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, expect

from tests.browser.site import OpenPerson, Person, Site

# The width of the widest number the list shows, as the browser would draw it, and the room left of the text.
NUMBER_ROOM = """item => {
  const pen = document.createElement("canvas").getContext("2d");
  pen.font = getComputedStyle(item).font;
  const number = `${item.parentElement.children.length}. `;
  const room = item.getBoundingClientRect().left - item.closest(".replies").getBoundingClientRect().left;
  return [pen.measureText(number).width, room];
}"""


def fill(person: Person, count: int = 20) -> None:
    for number in range(count):
        person.say(f"note number {number}")


def scroll_up(person: Person) -> Locator:
    replies = person.page.locator(".replies")
    replies.evaluate("element => { element.scrollTop = -element.scrollHeight }")
    expect(person.reply()).not_to_be_in_viewport()
    return replies


def test_sending_goes_to_the_end_of_the_replies(person: Person) -> None:
    fill(person)
    scroll_up(person)
    person.say("launch the rocket")
    expect(person.reply()).to_be_in_viewport(ratio=1)
    expect(person.button("Yes")).to_be_in_viewport(ratio=1)
    scroll_up(person)
    person.press(person.button("No"))
    expect(person.replies.last.locator(".said")).to_have_text("No")
    expect(person.reply()).to_be_in_viewport(ratio=1)


def test_an_older_reply_moves_nothing_while_scrolled_up(person: Person) -> None:
    fill(person)
    person.submit("wait for the signal")
    expect(person.reply()).to_have_text("...")
    replies = scroll_up(person)
    before = replies.evaluate("element => element.scrollTop"), person.replies.first.bounding_box()
    (person.site.data / "signal").touch()
    expect(person.reply()).to_have_text("Signal seen.")
    assert (replies.evaluate("element => element.scrollTop"), person.replies.first.bounding_box()) == before


def test_list_numbers_from_ten_are_not_cut_off(person: Person) -> None:
    fill(person, 12)
    needed, room = person.replies.last.evaluate(NUMBER_ROOM)
    assert needed <= room


@pytest.mark.parametrize("size", ["iphone"])
@pytest.mark.parametrize(("width", "height"), [(844, 390), (667, 375), (750, 342), (390, 450), (1366, 400)])
def test_a_short_screen_shows_the_question(person: Person, width: int, height: int) -> None:
    person.page.set_viewport_size({"width": width, "height": height})
    fill(person, 8)
    person.say("launch the rocket")
    for target in (person.replies.last, person.button("Yes"), person.button("No"), person.box):
        expect(target).to_be_in_viewport(ratio=1)


def test_a_server_that_cannot_work_says_jarvis_is_busy(site: Site, new_person: OpenPerson) -> None:
    """With an unusable database the socket is closed 1011 (contracts section 8)."""
    site.data.write_text("a file where the data folder should be", encoding="utf-8")
    site.start()
    person = new_person()
    person.open()
    expect(person.status).to_have_text("Jarvis is busy. Trying again in 10 seconds.")
    expect(person.send).to_be_disabled()
    person.go("Notes")
    expect(person.page.get_by_role("alert")).to_be_visible()
