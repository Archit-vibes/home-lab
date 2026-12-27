"""R-104 for what wave 1 has: no sideways scroll, nothing cut off, 44 px touch targets."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from tests.browser.site import Person

UNBROKEN = "W" * 300
WIDEST = "() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth"


def check_layout(person: Person) -> None:
    page = person.page
    assert page.evaluate(WIDEST) <= 0, "the page scrolls sideways"
    width = page.evaluate("innerWidth")
    controls = page.locator("a, button, input, select").filter(visible=True).all()
    boxes = []
    for control in controls:
        name = control.evaluate("element => element.textContent || element.ariaLabel")
        box = control.bounding_box()
        assert box, name
        assert box["width"] >= 44 and box["height"] >= 44, (name, box)
        assert box["x"] >= 0 and box["x"] + box["width"] <= width, (name, box)
        assert control.evaluate("element => element.tagName !== 'BUTTON' || element.scrollWidth <= element.clientWidth")
        boxes.append((name, box))
    for index, (name, a) in enumerate(boxes):
        for other, b in boxes[index + 1 :]:
            apart_x = a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
            apart_y = a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]
            assert apart_x or apart_y, f"{name} and {other} overlap"


def test_every_state_fits(person: Person) -> None:
    check_layout(person)
    person.say(f"note {UNBROKEN}")
    person.say("read my last note")
    person.say(f"<b>{UNBROKEN}</b>")
    person.say("launch the rocket")
    expect(person.question).to_be_visible()
    person.box.fill(UNBROKEN)
    check_layout(person)
    person.go("Notes")
    expect(person.notes).to_have_count(1)
    check_layout(person)
    person.go("Home")
    person.site.kill()
    expect(person.send).to_be_disabled()
    check_layout(person)


def test_small_text_does_not_zoom_the_phone(person: Person) -> None:
    """iOS zooms the page when a focused text box has letters under 16 px."""
    assert person.box.evaluate("element => parseFloat(getComputedStyle(element).fontSize)") >= 16


@pytest.mark.parametrize("command", ["read my last note", "launch the rocket"])
def test_reply_and_box_stay_in_view(person: Person, command: str) -> None:
    """After a long conversation the newest reply, its buttons and the text box can be seen without scrolling."""
    for number in range(20):
        person.say(f"note number {number}")
    person.say(command)
    expect(person.reply()).to_be_in_viewport()
    expect(person.box).to_be_in_viewport()
    if command == "launch the rocket":
        expect(person.button("Yes")).to_be_in_viewport()


def test_keyboard_only(person: Person) -> None:
    """The menu, the box and the buttons can be reached and used with the Tab key."""
    person.say("launch the rocket")
    person.page.reload()
    person.connected()
    person.say("launch the rocket")
    person.box.focus()
    person.page.keyboard.press("Shift+Tab")
    expect(person.button("No")).to_be_focused()
    person.page.keyboard.press("Shift+Tab")
    expect(person.button("Yes")).to_be_focused()
    person.page.keyboard.press("Enter")
    expect(person.reply()).to_have_text("Launched.")
