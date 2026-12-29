"""Which Google accounts there are, and which one was meant (D-077, D-079).

Accounts are added on the Accounts page: their names are in the database, each client and sign-in in private files
of the data folder, named after a random slot so that a rename moves nothing. The client pair of `.env`, when set,
is one more account (slot `env`) with `google_token.json`, as installs made before the page had it.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from typing import Any

from rapidfuzz import fuzz

from core.config import Settings
from core.db import FILE_NAME, Database
from core.text import normalize
from integrations.google import tokens

ENV_SLOT = "env"
ENV_NAME = "main"  # what the `.env` account is called until it is given a name
ID_NAME = "JARVIS_GOOGLE_CLIENT_ID"
SECRET_NAME = "JARVIS_GOOGLE_CLIENT_SECRET"
NONE_YET = "Google is not set up yet: add an account on the Accounts page."
_QUERY = "SELECT slot, name, also, is_default FROM google_accounts ORDER BY rowid"
_EVERYDAY = frozenset({"my", "the", "main", "default", "google", "gmail", "new", "latest", "recent", "unread"})
_AROUND = ("account", "calendar", "mail", "email")  # "to my college account"
CLOSE = 80  # how alike a heard name must be, and
LEAD = 10  # how far ahead of every other account


@dataclass(frozen=True)
class Account:
    slot: str = ENV_SLOT
    name: str = ENV_NAME
    also: tuple[str, ...] = ()  # "also heard as", the other spoken names
    default: bool = True

    @property
    def token_file(self) -> str:
        return tokens.FILE_NAME if self.slot == ENV_SLOT else f"google_token_{self.slot}.json"

    @property
    def client_file(self) -> str:
        return f"google_client_{self.slot}.json"

    def client(self, settings: Settings) -> tuple[str, str]:
        """Client id and secret, each empty when it is not there."""
        if self.slot == ENV_SLOT:
            return settings.secret(ID_NAME) or "", settings.secret(SECRET_NAME) or ""
        data = tokens.read(settings.data_dir, self.client_file)
        found = data.get("client_id"), data.get("client_secret")
        return (found[0] if isinstance(found[0], str) else ""), (found[1] if isinstance(found[1], str) else "")

    def signed_in(self, settings: Settings) -> bool:
        kept = tokens.load(settings.data_dir, self.token_file)
        client = self.client(settings)
        return kept is not None and all(client) and kept.client_id in ("", client[0])


def build(settings: Settings, rows: Sequence[Any]) -> list[Account]:
    """The default first, then in the order they were added; the `.env` account before the others."""
    env = bool(settings.secret(ID_NAME) and settings.secret(SECRET_NAME))
    found: list[Account] = []
    for row in rows:
        if row["slot"] == ENV_SLOT and not env:
            continue
        also = tuple(str(one) for one in json.loads(row["also"]))
        found.append(Account(row["slot"], row["name"], also, bool(row["is_default"])))
    found.sort(key=lambda one: one.slot != ENV_SLOT)
    if env and (not found or found[0].slot != ENV_SLOT):
        found.insert(0, Account(default=False))
    first = next((one for one in found if one.default), found[0] if found else None)
    if first is None:
        return []
    others = [replace(one, default=False) for one in found if one.slot != first.slot]
    return [replace(first, default=True), *others]


async def load(db: Database, settings: Settings) -> list[Account]:
    return build(settings, await db.fetch_all(_QUERY))


def load_blocking(settings: Settings) -> list[Account]:
    """For the sign-in command, which runs without the app."""
    path = settings.data_dir / FILE_NAME
    rows: list[Any] = []
    if path.is_file():
        with closing(sqlite3.connect(path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'google_accounts'").fetchone():
                rows = db.execute(_QUERY).fetchall()
    return build(settings, rows)


def names(found: Sequence[Account]) -> str:
    """ "main, college and work"."""
    listed = [account.name for account in found]
    return listed[0] if len(listed) == 1 else f"{', '.join(listed[:-1])} and {listed[-1]}"


def key(said: str) -> str:
    """What two spellings are compared as."""
    return normalize(said).replace(" ", "")


def _bare(said: str) -> str:
    """Without "my", "account" and the like around the name."""
    words = normalize(said).split()
    while words and words[0] in ("my", "the"):
        words.pop(0)
    while words and words[-1] in _AROUND:
        words.pop()
    return " ".join(words)


def find(found: Sequence[Account], said: str) -> Account | None:
    """The account that was meant: named exactly, or clearly the only close one. "my account" is the default."""
    if not found:
        return None
    bare = _bare(said)
    if not bare:
        return found[0]
    wanted = key(bare)
    spellings = {account: [key(one) for one in (account.name, *account.also)] for account in found}
    if exact := [account for account, keys in spellings.items() if wanted in keys]:
        return exact[0]
    if bare in _EVERYDAY or fuzz.ratio(wanted, "unread") >= CLOSE:  # "read my unred mail"
        return found[0]
    scores = sorted(
        ((max(fuzz.ratio(wanted, one) for one in keys), account) for account, keys in spellings.items()),
        key=lambda pair: pair[0],
        reverse=True,
    )
    if scores[0][0] < CLOSE or (len(scores) > 1 and scores[0][0] - scores[1][0] < LEAD):
        return None
    return scores[0][1]


def unknown(found: Sequence[Account], said: str) -> str:
    return f"I don't know an account called {' '.join(said.split())[:40]}. I know {names(found)}."
