"""The linked devices and their names (contracts sections 7 and 11)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from rapidfuzz import fuzz, process

from core.context import Context
from core.text import normalize
from integrations.homeassistant import HomeAssistant

NAME_CHARS = 60
HA_ENV = "JARVIS_HA_TOKEN"
MEANT, MEANT_LEAD = 75, 10  # how alike a heard name must be, and how far ahead of the next


@dataclass(frozen=True)
class Device:
    id: int
    name: str
    name_key: str
    entity_id: str


def name_key(name: str) -> str:
    """What two names are compared by: case, punctuation and a leading "the" do not count (D-037)."""
    words = normalize(name).split()
    if words[:1] == ["the"]:
        words = words[1:]
    return " ".join(words)


def closest(key: str, devices: Sequence[Device]) -> Device | None:
    """The linked device whose name is most like `key`. Only ever to be named in a reply, never switched."""
    found = process.extractOne(key, [device.name_key for device in devices], scorer=fuzz.ratio)
    return devices[found[2]] if found else None


def _alike(one: str, other: str) -> float:
    """With and without spaces: speech to text joins and splits words ("deskland")."""
    return float(max(fuzz.ratio(one, other), fuzz.ratio(one.replace(" ", ""), other.replace(" ", ""))))


def meant(key: str, devices: Sequence[Device]) -> Device | None:
    """The one device `key` is close to, clearly ahead of every other. Numbers must be the same ones."""
    words = key.split()
    if words[:1] and words[0] in ("this", "that", "my"):  # "this lamp": the only name that ends so
        rest = words[1:]
        ending = [d for d in devices if rest and d.name_key.split()[-len(rest) :] == rest]
        if len(ending) == 1:
            return ending[0]
    ranked = sorted(((_alike(key, d.name_key), d) for d in devices), key=lambda pair: pair[0], reverse=True)
    if not ranked or ranked[0][0] < MEANT or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < MEANT_LEAD):
        return None
    found = ranked[0][1]
    return found if re.findall(r"\d+", key) == re.findall(r"\d+", found.name_key) else None


async def linked(ctx: Context) -> list[Device]:
    rows = await ctx.db.fetch_all("SELECT id, name, name_key, home_assistant_id FROM devices ORDER BY id")
    return [Device(row["id"], row["name"], row["name_key"], row["home_assistant_id"]) for row in rows]


def url_problem(url: object) -> str | None:
    if isinstance(url, str):
        try:
            parts = urlsplit(url)
            if parts.scheme in ("http", "https") and parts.hostname and parts.port != 0 and not parts.username:
                return None
        except ValueError:  # a port that is not a number
            pass
    return "url must be an http address such as http://homeassistant:8123."


def client(ctx: Context) -> HomeAssistant:
    """Only for a skill that is set up: core answers for a missing token or url before a handler runs."""
    token = ctx.settings.secret(HA_ENV)
    assert token is not None
    return HomeAssistant(ctx.http, ctx.config["url"], token)
