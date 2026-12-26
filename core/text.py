"""Normalising text for fixed words and names (contracts section 6). Free text is never normalised."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    """One word of a text: its normalised form and where it sits in the original."""

    norm: str
    start: int
    end: int


def _strip_punctuation(raw: str) -> str:
    """Drop punctuation and symbols, keeping an apostrophe only inside a word."""
    kept = "".join(c for c in raw if c == "'" or unicodedata.category(c)[0] not in "PS")
    return kept.strip("'")


def words(text: str) -> list[Word]:
    """The words of `text`, leaving out runs that are only punctuation. "what is" counts as "what's"."""
    found: list[Word] = []
    for match in re.finditer(r"\S+", text):
        norm = _strip_punctuation(match.group().casefold().replace("\u2019", "'"))
        if not norm:
            continue
        if norm == "is" and found and found[-1].norm == "what":
            found[-1] = Word("what's", found[-1].start, match.end())
        else:
            found.append(Word(norm, match.start(), match.end()))
    return found


def normalize(text: str) -> str:
    return " ".join(word.norm for word in words(text))
