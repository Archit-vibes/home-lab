"""R-055 and R-104: switching by click, and every screen fitting the phone and the laptop."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from tests.browser.site import Person
from tests.browser.test_layout import check_layout


def choices(person: Person) -> Locator:
    return person.page.get_by_role("group", name="Who is listening").get_by_role("button")


def test_click_and_name_switch(person: Person) -> None:
    listed = person.get("api/personalities")
    first, second = sorted(listed["items"], key=lambda item: item["id"] != listed["active"])[:2]
    one, two = (choices(person).filter(has_text=item["name"]) for item in (first, second))
    theme = person.page.locator("html")
    expect(one).to_have_attribute("aria-pressed", "true")
    expect(theme).to_have_attribute("data-theme", first["theme"])

    person.press(two)
    expect(two).to_have_attribute("aria-pressed", "true")
    expect(theme).to_have_attribute("data-theme", second["theme"])
    person.page.reload()
    expect(two).to_have_attribute("aria-pressed", "true")
    assert two.locator("img").evaluate("image => image.naturalWidth") > 0

    person.connected()
    person.say(f"{first['name']}, what time is it")
    expect(one).to_have_attribute("aria-pressed", "true")


def test_every_screen_fits(person: Person) -> None:
    page = person.page
    expect(choices(person).first).to_be_visible()
    for name in ("Talk", "Send"):
        expect(page.get_by_role("button", name=name, exact=True)).to_be_visible()
    for heading in ("Recent commands", "Devices", "Server"):
        expect(page.get_by_role("heading", name=heading)).to_be_visible()
    check_layout(person)
    links = page.get_by_role("navigation").get_by_role("link")
    for title in links.all_inner_texts():
        person.go(title)
        expect(page.get_by_text("Loading...")).to_have_count(0)
        check_layout(person)
    person.go("Setup")
    person.press(page.get_by_role("button", name="Lock now"))
    expect(page.get_by_role("button", name="Unlock", exact=True)).to_be_visible()
    check_layout(person)
