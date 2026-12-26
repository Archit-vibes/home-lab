"""Cut a reply into the pieces that are spoken one at a time."""

from __future__ import annotations

import re

# About 16 seconds of speech, or 700 KB of WAV: a longer piece would hold up a slow phone's connection.
MAX_CHARS = 250
_END = re.compile(r"(?<=[.!?\u2026])[\"'\u201d\u2019)]*\s+|\n+")
_HAS_SOUND = re.compile(r"\w")


def _cut(sentence: str, limit: int) -> list[str]:
    """At the last comma that fits, else the last space, else at the limit."""
    pieces = []
    while len(sentence) > limit:
        head = sentence[: limit + 1]
        at = max(head.rfind(mark) for mark in (", ", "; ", ": "))
        at = at + 1 if at > 0 else head.rfind(" ")
        at = at if at > 0 else limit
        pieces.append(sentence[:at])
        sentence = sentence[at:].lstrip()
    return [*pieces, sentence]


def sentences(text: str, limit: int = MAX_CHARS) -> list[str]:
    """In order. Pieces with nothing to say are left out."""
    found: list[str] = []
    start = 0
    for end in [*_END.finditer(text), None]:
        sentence = text[start : end.end() if end else len(text)].strip()
        start = end.end() if end else len(text)
        found += [piece for piece in _cut(sentence, limit) if _HAS_SOUND.search(piece)]
    return found
