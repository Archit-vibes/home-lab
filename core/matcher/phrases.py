"""Command phrases: fixed words and `{placeholders}` (contracts sections 4 and 6)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from core.text import words

PLACEHOLDERS = ("text", "name", "event", "day", "time", "account", "number")
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


@dataclass(frozen=True)
class Phrase:
    """`fixed[i]` stands before `slots[i]`, so there is always one more fixed group (possibly empty) than slots."""

    fixed: tuple[tuple[str, ...], ...]
    slots: tuple[str, ...]

    @property
    def fixed_count(self) -> int:
        return sum(len(group) for group in self.fixed)

    @property
    def key(self) -> str:
        """The normalised phrase, unique among the commands."""
        parts: list[str] = []
        for index, group in enumerate(self.fixed):
            parts.extend(group)
            if index < len(self.slots):
                parts.append(f"{{{self.slots[index]}}}")
        return " ".join(parts)


def parse(phrase: str) -> Phrase:
    """Split a phrase that `validate` accepts."""
    pieces = _PLACEHOLDER.split(phrase)
    return Phrase(tuple(tuple(w.norm for w in words(piece)) for piece in pieces[::2]), tuple(pieces[1::2]))


def without_slots(phrase: str) -> str:
    """The words of the phrase as written, without its placeholders."""
    return " ".join(_PLACEHOLDER.sub(" ", phrase).split())


def validate(phrase: str, params: Sequence[str], max_chars: int) -> str | None:
    """Why the phrase is refused, or None."""
    if not phrase.strip():
        return "The phrase is empty."
    if len(phrase) > max_chars:
        return f"The phrase is over {max_chars} characters."
    if any(brace in _PLACEHOLDER.sub(" ", phrase) for brace in "{}"):
        return "The phrase has a bracket without its pair."
    parsed = parse(phrase)
    if unknown := [slot for slot in parsed.slots if slot not in PLACEHOLDERS]:
        return f"Unknown placeholder {{{unknown[0]}}}."
    if sorted(parsed.slots) != sorted(params) or len(set(parsed.slots)) != len(parsed.slots):
        wanted = ", ".join(f"{{{name}}}" for name in params) or "no placeholders"
        return f"This action needs exactly: {wanted}."
    if not parsed.fixed_count:
        return "The phrase needs at least one fixed word."
    if not all(parsed.fixed[1:-1]):
        return "Two placeholders need a word between them."
    return None
