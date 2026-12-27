"""D-075: an unclear input that is close enough runs. The inputs are what speech to text wrote for Archit."""

from __future__ import annotations

from datetime import datetime
from importlib import import_module
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

from core.config import ROOT, MatchConfig
from core.matcher import Match, Matcher, _Command, phrases

NOW = datetime(2026, 12, 27, 9, tzinfo=ZoneInfo("Asia/Kolkata"))
devices_of = import_module("skills.smarthome.devices")


def shipped() -> Matcher:
    matcher = Matcher(None, None, MatchConfig(), 200)  # type: ignore[arg-type]
    for path in sorted((ROOT / "skills").glob("*/skill.yaml")):
        skill = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        for name, action in skill["actions"].items():
            matcher._commands += [
                _Command(
                    p,
                    phrases.parse(p),
                    skill["name"],
                    name,
                    action.get("confirm", False),
                    action.get("close_match", False),
                )
                for p in action["phrases"]
            ]
    return matcher


def ran(text: str) -> str | None:
    found = shipped().match(text, NOW, spoken=True)
    return f"{found.skill}.{found.action}" if isinstance(found, Match) else None


@pytest.mark.parametrize(
    ("said", "action"),
    [
        ("read my 100 mails", "mail.unread"),
        ("is my unread mails", "mail.unread"),
        ("read my unread mails", "mail.unread"),
        ("tell me among them", "chat.monologue"),
        ("the last monologue", "chat.monologue"),
        ("tell me I'm a monologue", "chat.monologue"),
        ("tell me a monon dog", "chat.monologue"),
        ("what's on the calendar today", "calendar.today"),
        # The device's name is the skill's to judge (tests/smarthome).
        ("turn off this lamp", "smarthome.turn_off"),
        ("turn off the desk now", "smarthome.turn_off"),
        ("is Deskland on", "smarthome.status"),
    ],
)
def test_a_close_input_runs(said: str, action: str) -> None:
    assert ran(said) == action


@pytest.mark.parametrize(
    "said",
    [
        "tell me I'm on a lot",  # these two score below "tell me more than all": only suggested
        "tell me I'm on a low",
        "the name of the Lord",
        "tell me more than all",
        "Remi, 100 Neel",
        "is not by Oatme",
        "no call the dentist",
        "are GMAT on Friday at 6 p.m",
        "calendar",
        "turn left at the end of the road",
        "I was reading a book about mountains yesterday",
        "Tell me I'm not going to be late",
        "My monologue at the theatre went quite well",
        "We should add more salt to the soup",
        "The server at the restaurant was very kind",
        "She wrote a note and left it on the table",
        "What a lovely day for a walk in the park",
        "I don't know what he is talking about",
        "Can you believe the time flies so fast?",
        "The mail arrived late again this morning",
        "The desk lamp was my grandmother's",
        "yes please",
    ],
)
def test_the_rest_runs_nothing(said: str) -> None:
    assert ran(said) is None


@pytest.mark.parametrize(
    ("heard", "meant"),
    [
        ("this lamp", "desk lamp"),
        ("Deskland", "desk lamp"),
        ("desk now", None),
        ("desk fan", None),
        ("that light", "ceiling light"),
        ("lamp", None),
    ],
)
def test_a_misheard_device_name_counts_only_when_close(heard: str, meant: str | None) -> None:
    devices = [
        devices_of.Device(1, "desk lamp", "desk lamp", "a"),
        devices_of.Device(2, "ceiling light", "ceiling light", "b"),
    ]
    found = devices_of.meant(devices_of.name_key(heard), devices)
    assert (found.name if found else None) == meant


def test_two_devices_alike_or_another_number_are_never_guessed() -> None:
    lamps = [
        devices_of.Device(1, "desk lamp 1", "desk lamp 1", "a"),
        devices_of.Device(2, "desk lamp 2", "desk lamp 2", "b"),
    ]
    assert devices_of.meant("desk lamp", lamps) is None
    assert devices_of.meant("desk lamp 3", lamps[:1]) is None
