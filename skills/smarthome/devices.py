"""The linked devices and their names (contracts sections 7 and 11)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from rapidfuzz import fuzz, process

from core.context import Context
from core.text import normalize
from integrations.homeassistant import HomeAssistant

NAME_CHARS = 60
HA_ENV = "JARVIS_HA_TOKEN"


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
