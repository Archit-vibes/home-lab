"""The installed personalities and the active one (contracts sections 5 and 10)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Set
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from core.context import SafeLogger
from core.db import Database

ACTIVE = "active_personality"
KNOWN = "known_personalities"


@dataclass(frozen=True)
class Personality:
    id: str
    name: str
    also_heard_as: tuple[str, ...]
    theme: str
    voice_engine: Literal["piper", "kokoro"]
    voice: str
    pitch: float
    greetings: tuple[str, ...]
    filler: tuple[str, ...]
    replies: Mapping[str, tuple[str, ...]]  # `file:` entries already read


def known_ids(stored: str | None) -> set[str]:
    """The ids in the `known_personalities` setting."""
    return set(json.loads(stored)) if stored else set()


class Personalities:
    def __init__(self, db: Database, directory: Path, default: str) -> None:
        self._db = db
        self._directory = directory
        self._default = default
        self._loaded: dict[str, Personality] = {}
        self._avatars: dict[str, Path] = {}

    async def load(self, name_similarity: int, first_words: Set[str], log: SafeLogger) -> None:
        """Read the folder. Raises when no personality at all can be loaded."""
        from core.personalities.loader import load  # it builds `Personality`, so it cannot be imported above

        row = await self._db.fetch_one("SELECT value FROM settings WHERE key = ?", (KNOWN,))
        known = known_ids(row["value"] if row else None)
        loaded = load(self._directory, known, name_similarity, first_words, log, self._default)
        if not loaded:
            raise RuntimeError(f"no personality could be loaded from {self._directory}")
        self._loaded = {personality.id: personality for personality, _ in loaded}
        self._avatars = {personality.id: avatar for personality, avatar in loaded}
        await self._store(KNOWN, json.dumps(sorted(self._loaded)))

    async def _store(self, key: str, value: str) -> None:
        await self._db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def all(self) -> list[Personality]:
        return [self._loaded[id] for id in sorted(self._loaded)]

    def get(self, id: str) -> Personality | None:
        return self._loaded.get(id)

    def avatar(self, id: str) -> Path | None:
        return self._avatars.get(id)

    async def active(self) -> Personality:
        """The stored one; if it is gone, the configured default or the first installed."""
        row = await self._db.fetch_one("SELECT value FROM settings WHERE key = ?", (ACTIVE,))
        stored = self.get(row["value"]) if row else None
        return stored or self.get(self._default) or self.all()[0]

    async def set_active(self, id: str) -> None:
        if id not in self._loaded:
            raise KeyError(id)
        await self._store(ACTIVE, id)
