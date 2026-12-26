"""The notes screen after an outage, and the page's icon."""

from __future__ import annotations

from playwright.sync_api import expect

from tests.browser.site import RECONNECT_MS, Person


def test_the_notes_screen_recovers_when_the_server_returns(person: Person) -> None:
    person.say("note buy milk")
    person.site.stop()
    person.go("Notes")
    alert = person.page.get_by_role("alert")
    expect(alert).to_have_text("Can't reach Jarvis.")
    person.site.start()
    expect(person.notes).to_have_count(1, timeout=RECONNECT_MS)
    expect(alert).to_have_count(0)


def test_the_page_names_an_icon_that_is_there(person: Person) -> None:
    """Without one a browser asks for /favicon.ico, which is not there."""
    icon = person.page.locator("link[rel=icon]")
    expect(icon).to_have_count(1)
    response = person.page.request.get(person.site.url + str(icon.get_attribute("href")).lstrip("/"))
    assert response.ok, response.status
    assert response.headers["content-type"].startswith("image/svg+xml")
