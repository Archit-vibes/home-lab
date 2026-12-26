"""Every wave 1 command, typed on the page and read from the reply area and the notes screen."""

from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import expect

from tests.browser.site import OpenPerson, Person, Site

NOT_UNDERSTOOD = "Sorry, I didn't understand that."
GREETINGS = {
    "jarvis": ("Online and listening.", "At your service."),
    "yuki": ("Hi, I'm here.", "You called? Here I am."),
}


def test_first_load(person: Person) -> None:
    expect(person.page).to_have_title("Jarvis")
    expect(person.page.get_by_role("heading", name="Jarvis")).to_be_visible()
    expect(person.box).to_be_visible()
    expect(person.replies).to_have_count(0)
    expect(person.question).to_have_count(0)
    person.go("Notes")
    expect(person.page.get_by_text("No notes yet.")).to_be_visible()
    person.go("Home")
    expect(person.box).to_be_visible()


def test_save_a_note_and_read_it_back(person: Person) -> None:
    """R-102, R-024, R-025."""
    assert person.say("read my last note") == "You have no notes."
    assert person.say("read my notes") == "You have no notes."
    assert person.say("note abc") == "Noted."
    expect(person.box).to_have_value("")
    expect(person.replies.last).to_contain_text("note abc")
    assert person.say("write down call the bank") == "Noted."
    assert person.say("read my last note") == "Your last note: call the bank"
    assert person.saved_notes() == ["abc", "call the bank"]


def test_seven_notes(site: Site, new_person: OpenPerson) -> None:
    """R-026: five are read out, the screen lists all seven, newest first, with the local time."""
    site.now = "2027-01-01T04:30:00+00:00"
    site.start()
    person = new_person()
    person.open()
    names = ["one", "two", "three", "four", "five", "six", "seven"]
    for name in names:
        person.say(f"note {name}")
    newest = names[::-1]
    assert person.say("read my notes").split("\n") == ["You have 7 notes. The newest 5 are:", *newest[:5]]
    person.go("Notes")
    expect(person.page.get_by_text("7 notes", exact=True)).to_be_visible()
    expect(person.notes.locator("p")).to_have_text(newest)
    expect(person.notes.first.locator("time")).to_have_text(re.compile(r"^0?1/0?1/2027, 10:00:00\sam$", re.IGNORECASE))


def test_commands_sent_quickly_keep_their_order(person: Person) -> None:
    """Sent one after another without waiting, as someone emptying their head would."""
    names = [f"thought {number}" for number in range(1, 13)]
    for name in names:
        person.submit(f"note {name}")
    expect(person.replies.locator("p:last-child")).to_have_text(["Noted."] * len(names))
    assert person.saved_notes() == names


@pytest.mark.parametrize(
    "text",
    [
        "Buy  2% milk, NOT soy!",
        "read my notes",
        "launch the rocket",
        "नमस्ते दुनिया ☕ 👩‍🚀",
        "Jarvis, note yes",
        '"quoted" \\n {text}',
    ],
)
def test_note_text_is_kept_exactly(person: Person, text: str) -> None:
    """R-015, R-016: free text is neither changed nor run."""
    assert person.say(f"  note {text}  ") == "Noted."
    assert person.say("read my last note") == f"Your last note: {text}"
    person.go("Notes")
    expect(person.notes).to_have_count(1)
    assert person.notes.first.locator("p").evaluate("element => element.textContent") == text


@pytest.mark.parametrize(
    ("utc", "time"),
    [("04:30", "10:00 am"), ("06:30", "12:00 pm"), ("18:30", "12:00 am"), ("15:35", "9:05 pm"), ("18:29", "11:59 pm")],
)
def test_time(site: Site, new_person: OpenPerson, utc: str, time: str) -> None:
    site.now = f"2027-01-01T{utc}:00+00:00"
    site.start()
    person = new_person()
    person.open()
    assert person.say("what time is it") == f"It's {time}."


@pytest.mark.parametrize(
    ("utc", "date"),
    [("2027-01-01T18:29", "Friday, 1 January 2027"), ("2027-01-01T18:30", "Saturday, 2 January 2027")],
)
def test_date(site: Site, new_person: OpenPerson, utc: str, date: str) -> None:
    """The date changes at midnight in India, not in UTC."""
    site.now = f"{utc}:00+00:00"
    site.start()
    person = new_person()
    person.open()
    for text in ("what's the date", "What is the date?", "What\u2019s the date?"):
        assert person.say(text) == f"It's {date}."


def test_real_clock(person: Person) -> None:
    zone = ZoneInfo("Asia/Kolkata")

    def told(moment: datetime) -> str:
        return f"It's {moment.hour % 12 or 12}:{moment.minute:02d} {'am' if moment.hour < 12 else 'pm'}."

    before = datetime.now(zone)
    reply = person.say("what time is it")
    assert reply in (told(before), told(datetime.now(zone)))


@pytest.mark.parametrize("text", ["Jarvis, note buy milk", "jarvis note buy milk", "JARVIS: note buy milk"])
def test_wake_name_is_not_part_of_the_command(person: Person, text: str) -> None:
    assert person.say(text) == "Noted."
    assert person.saved_notes() == ["buy milk"]


def test_a_name_switches_and_stays(person: Person) -> None:
    """Also when the rest is unclear, after a reload and after a restart."""

    def active() -> str:
        return str(person.get("api/personalities")["active"])

    assert active() == "jarvis"
    assert person.say("Jarvis") in GREETINGS["jarvis"]
    assert person.say("yuki!") in GREETINGS["yuki"]
    assert active() == "yuki"
    person.say("what time is it")
    assert active() == "yuki"
    assert person.say("Jarvis, zzzz qqqq") == NOT_UNDERSTOOD
    assert active() == "jarvis"
    assert person.say("Yuki, note tea") == "Noted."
    person.page.reload()
    person.connected()
    person.say("read my last note")
    assert active() == "yuki"
    person.site.stop()
    person.site.start()
    person.page.reload()
    person.connected()
    assert active() == "yuki"


def test_typing_slip_still_runs(person: Person) -> None:
    person.say("note abc")
    assert person.say("raed my last note") == "Your last note: abc"


def test_unclear_input_runs_nothing(person: Person) -> None:
    """R-017."""
    reply = person.say("reed last nots please now")
    assert re.fullmatch(r"I didn't run anything\. Did you mean “(read my last note|read my notes)”\?", reply)
    assert person.say("zzzz qqqq") == NOT_UNDERSTOOD
    assert person.say("note") == NOT_UNDERSTOOD or "Did you mean" in person.reply().inner_text()
    assert person.saved_notes() == []


def test_empty_input_sends_nothing(person: Person) -> None:
    for text in ("", "   "):
        person.submit(text)
    person.say("note abc")
    expect(person.replies).to_have_count(1)


def test_typed_key_by_key(person: Person) -> None:
    person.press(person.box)
    person.page.keyboard.type("note typed by hand")
    person.page.keyboard.press("Enter")
    expect(person.reply()).to_have_text("Noted.")
    expect(person.box).to_be_focused()
    person.page.keyboard.type("read my last note")
    person.page.keyboard.press("Enter")
    expect(person.reply()).to_have_text("Your last note: typed by hand")


def test_replies_stay_while_the_notes_screen_is_open(person: Person) -> None:
    person.say("note abc")
    person.box.fill("half a comm")
    person.go("Notes")
    expect(person.notes).to_have_count(1)
    person.page.go_back()
    expect(person.replies).to_have_count(1)
    expect(person.box).to_have_value("half a comm")


def test_reload_keeps_the_notes_and_the_open_screen(person: Person) -> None:
    person.say("note abc")
    person.go("Notes")
    person.page.reload()
    expect(person.notes.locator("p")).to_have_text(["abc"])
    person.go("Home")
    person.connected()
    assert person.say("read my last note") == "Your last note: abc"
