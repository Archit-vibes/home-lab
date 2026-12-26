"""Normalising text for fixed words and names (contracts section 6). Free text is never normalised."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass

APOSTROPHES = ("'", "\u2019")


@dataclass(frozen=True)
class Word:
    """One word of a text: its normalised form and where it sits in the original."""

    norm: str
    start: int
    end: int


def _plain(char: str) -> bool:
    """Not a space, punctuation or symbol."""
    return not char.isspace() and unicodedata.category(char)[0] not in "PS"


def _in_word(text: str, index: int) -> bool:
    """Punctuation, symbols and spaces separate words; an apostrophe between two letters does not."""
    if not 0 <= index < len(text):
        return False
    if text[index] in APOSTROPHES:
        return 0 < index < len(text) - 1 and _plain(text[index - 1]) and _plain(text[index + 1])
    return _plain(text[index])


def _runs(text: str) -> Iterator[tuple[int, int]]:
    start = None
    for index in range(len(text) + 1):
        if _in_word(text, index):
            start = index if start is None else start
        elif start is not None:
            yield start, index
            start = None


def words(text: str) -> list[Word]:
    """The words of `text`. "what is" counts as "what's"."""
    found: list[Word] = []
    for start, end in _runs(text):
        norm = text[start:end].casefold().replace("\u2019", "'")
        if norm == "is" and found and found[-1].norm == "what":
            found[-1] = Word("what's", found[-1].start, end)
        else:
            found.append(Word(norm, start, end))
    return found


def encodable(text: str) -> str:
    """`text` with each lone surrogate (half a character, which JSON allows) replaced, so it can be stored and sent."""
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def normalize(text: str) -> str:
    return " ".join(word.norm for word in words(text))
