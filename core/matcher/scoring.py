"""Lay one phrase over the input words, score it and read its placeholders (contracts section 6)."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from rapidfuzz import fuzz

from core.matcher.daytime import PASSED, RELATIVE_DAYS, DayTimeError, parse_day, parse_time, passed
from core.matcher.phrases import Phrase
from core.text import Word

# Placeholders that are kept as written: the fixed words around them must be exact (D-053), and marks
# standing apart belong to them (D-054).
FREE_TEXT = frozenset({"text", "event"})
# Marks attached to the fixed word before. ".env", "-5" and "(x)" keep theirs.
_ATTACHED = re.compile(r"^[,.:;!?\-\u2013\u2014]*")
# For the other placeholders, marks standing alone go too.
_LEADING_SEPARATORS = re.compile(r"^[,.:;!?\-\u2013\u2014]*(?:\s+[,.:;!?\-\u2013\u2014]+(?=\s))*")
_TRAILING_SEPARATORS = ",:;-\u2013\u2014 \t\r\n"
_APART_AT_END = re.compile(r"\s[,.:;!?\-\u2013\u2014]+\s+$")


@dataclass(frozen=True)
class Candidate:
    eligible: bool  # False: the phrase can only be suggested
    exact: bool  # every fixed word is as written
    score: float
    fixed_count: int
    args: dict[str, Any]
    error: str | None = None  # an unclear or past day or time
    split: tuple[int, ...] = ()  # where the placeholders start, the last one first; later is preferred


def _ratio(fixed: Sequence[str], taken: Sequence[str]) -> float:
    return float(fuzz.ratio(" ".join(fixed), " ".join(taken)))


def _compare(fixed: Sequence[str], taken: Sequence[str]) -> tuple[bool, bool, float]:
    """(eligible, exact, score). A fixed word of three letters or fewer must match exactly."""
    exact = list(fixed) == list(taken)
    eligible = len(fixed) == len(taken) and all(f == t for f, t in zip(fixed, taken, strict=True) if len(f) <= 3)
    return eligible, exact, 100.0 if exact else _ratio(fixed, taken)


def _variants(phrase: Phrase) -> Iterator[tuple[Phrase, dict[str, str]]]:
    """The phrase, and for "on {day}" the forms "today" and "tomorrow" without "on"."""
    yield phrase, {}
    for index, slot in enumerate(phrase.slots):
        before = phrase.fixed[index]
        if slot != "day" or before[-1:] != ("on",):
            continue
        for day in RELATIVE_DAYS:
            joined = (*before[:-1], day, *phrase.fixed[index + 1])
            fixed = (*phrase.fixed[:index], joined, *phrase.fixed[index + 2 :])
            yield Phrase(fixed, phrase.slots[:index] + phrase.slots[index + 1 :]), {"day": day}


def _placements(phrase: Phrase, said: Sequence[str]) -> Iterator[tuple[int, ...]]:
    """Every start index for each fixed group: the first at the start, the others after it, in order.

    A last group of words is tried away from the end too: such a fit leaves words over and is only ever suggested.
    """
    sizes = [len(group) for group in phrase.fixed]
    last = len(said) - sizes[-1]

    def place(group: int, earliest: int) -> Iterator[tuple[int, ...]]:
        final = group == len(sizes) - 1
        if final and not sizes[group]:
            if last >= earliest:
                yield (last,)
            return
        for start in range(earliest, (last if final else last - sizes[group]) + 1):
            words = phrase.fixed[group]
            # Short words must match exactly anyway, so other places between placeholders need not be tried.
            if not final and any(len(word) <= 3 and said[start + i] != word for i, word in enumerate(words)):
                continue
            if final:
                yield (start,)
                continue
            for rest in place(group + 1, start + len(words)):
                yield (start, *rest)

    if last >= sizes[0]:
        for rest in place(1, sizes[0]):
            yield (0, *rest)


def _contents(phrase: Phrase, starts: tuple[int, ...], words: Sequence[Word], text: str) -> list[str] | None:
    """What each placeholder covers, cut from the original text. None when one would be empty.

    Punctuation attached to a fixed word is left out: "note: x" gives "x". Marks with a space on both
    sides stay in free text ("note - x" gives "- x") and are left out of everything else.
    """
    contents = []
    for index in range(len(phrase.slots)):
        end_of_fixed = starts[index] + len(phrase.fixed[index])
        following = starts[index + 1]
        end = words[following].start if phrase.fixed[index + 1] else len(text)
        content = text[words[end_of_fixed - 1].end if end_of_fixed else 0 : end]
        free = phrase.slots[index] in FREE_TEXT
        if end_of_fixed:
            content = (_ATTACHED if free else _LEADING_SEPARATORS).sub("", content)
        if phrase.fixed[index + 1] and not (free and _APART_AT_END.search(content)):
            content = content.rstrip().rstrip(_TRAILING_SEPARATORS)
        content = content.strip()
        if not content:
            return None
        contents.append(content)
    return contents


def _read_args(raw: dict[str, str], now: datetime) -> tuple[dict[str, Any], str | None]:
    args: dict[str, Any] = dict(raw)
    try:
        if "time" in raw:
            args["time"] = parse_time(raw["time"])
        if "day" in raw:
            args["day"] = parse_day(raw["day"], now.date(), args.get("time"), now)
    except DayTimeError as exc:
        return {}, str(exc)
    if passed(args, now):
        return {}, PASSED
    return args, None


def _partial(phrase: Phrase, said: Sequence[str]) -> Candidate:
    """A phrase that does not fit the input: scored on its opening words, for a suggestion only."""
    opening = phrase.fixed[0]
    taken = said[: len(opening)] if phrase.slots else said
    score = _ratio(opening, taken) if opening else 0.0
    return Candidate(False, False, score, phrase.fixed_count, {})


def _candidate(
    phrase: Phrase, preset: dict[str, str], words: Sequence[Word], text: str, now: datetime
) -> Iterator[Candidate]:
    said = [word.norm for word in words]
    if not phrase.slots:
        eligible, exact, score = _compare(phrase.fixed[0], said)
        args, error = _read_args(preset, now)
        yield Candidate(eligible, exact, score, phrase.fixed_count, args, error)
        return
    for starts in _placements(phrase, said):
        contents = _contents(phrase, starts, words, text)
        if contents is None:
            continue
        fixed = [word for group in phrase.fixed for word in group]
        taken = [said[start + i] for start, group in zip(starts, phrase.fixed, strict=True) for i in range(len(group))]
        eligible, exact, score = _compare(fixed, taken)
        # One word is too little to guess from ("not sure" is not "note"), and a guess must not save words (D-053).
        if phrase.fixed_count == 1 or FREE_TEXT.intersection(phrase.slots):
            eligible = eligible and exact
        if phrase.fixed[-1] and starts[-1] + len(phrase.fixed[-1]) != len(said):
            eligible, exact = False, False  # words nothing takes: never a match
        args, error = _read_args(preset | dict(zip(phrase.slots, contents, strict=True)), now)
        begins = [start + len(group) for start, group in zip(starts, phrase.fixed, strict=True)]
        split = tuple(reversed(begins[: len(phrase.slots)]))
        yield Candidate(eligible, exact, score, phrase.fixed_count, args, error, split)


def best(phrase: Phrase, words: Sequence[Word], text: str, now: datetime) -> Candidate:
    """The best way `phrase` fits `text`: a usable day and time first, then the latest split."""
    found = (
        candidate
        for variant, preset in _variants(phrase)
        for candidate in _candidate(variant, preset, words, text, now)
    )
    otherwise = _partial(phrase, [word.norm for word in words])
    everything = any("all" in group for group in phrase.fixed) and all(word.norm != "all" for word in words)
    if "account" in phrase.slots or everything:
        # Exact or not meant at all: naming an account, or asking for "all", is never a guess and must not stand in
        # the way of the command that is close.
        found = (candidate for candidate in found if candidate.exact)
        otherwise = Candidate(False, False, 0.0, phrase.fixed_count, {})
    return max(found, key=lambda c: (c.eligible, c.exact, c.error is None, c.score, c.split), default=otherwise)
