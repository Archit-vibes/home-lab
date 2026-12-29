"""Match input text to a command: rank every phrase, run only a clear winner (contracts section 6)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import TYPE_CHECKING, Any

from rapidfuzz import fuzz

from core.config import MatchConfig
from core.db import Database
from core.matcher import phrases, scoring
from core.text import Word, words

if TYPE_CHECKING:
    from core.skills import Skills

# What speech to text writes for a command's first word, measured on synthetic voices (AC-18, D-067). Accepted for
# spoken input only, and only for an action that asks before it does anything.
_MISHEARD = {"ad": "add", "at": "add", "ed": "add"}
# "at" and "Ed" also start ordinary sentences, which go on with one of these. An event's title hardly ever does.
_ORDINARY_STARTS = frozenset({"at", "ed"})
_ORDINARY_NEXT = frozenset(
    {
        "a",
        "an",
        "the",
        "my",
        "our",
        "your",
        "his",
        "her",
        "their",
        "this",
        "that",
        "these",
        "those",
        "some",
        "any",
        "no",
        "what",
        "which",
        "to",
        "is",
        "was",
        "it",
        "we",
        "you",
        "he",
        "she",
        "they",
    }
)


@dataclass(frozen=True)
class Match:
    skill: str
    action: str
    args: dict[str, Any]
    phrase: str
    score: float


@dataclass(frozen=True)
class Suggestion:
    phrase: str
    score: float


@dataclass(frozen=True)
class BadArgs:
    skill: str
    action: str
    phrase: str
    message: str


@dataclass(frozen=True)
class _Command:
    phrase: str
    parsed: phrases.Phrase
    skill: str
    action: str
    asks: bool  # for a yes or no, before anything is done
    close: bool = False  # may run on a close match


class Matcher:
    """Holds the commands in memory. Call `reload` after writing the `commands` table."""

    def __init__(self, db: Database, skills: Skills, config: MatchConfig, phrase_chars: int) -> None:
        self._db = db
        self._skills = skills
        self._config = config
        self._phrase_chars = phrase_chars
        self._commands: list[_Command] = []
        self.private_first_words: frozenset[str] = frozenset()  # what may start an unclear private command

    async def reload(self) -> None:
        rows = await self._db.fetch_all(
            "SELECT phrase, skill, action, enabled FROM commands WHERE deleted = 0 ORDER BY id"
        )
        commands: list[_Command] = []
        private: set[str] = set()
        for row in rows:
            params = self._skills.params(row["skill"], row["action"])
            if params is None or self.validate(row["phrase"], params):
                continue  # the skill is gone or changed: the row stays and runs nothing
            parsed = phrases.parse(row["phrase"])
            declared = self._skills.action(row["skill"], row["action"])
            if declared and declared.private:
                private.update(parsed.fixed[0][:1])
            if row["enabled"]:
                asks = bool(declared and declared.confirm)
                close = bool(declared and declared.close_match)
                commands.append(_Command(row["phrase"], parsed, row["skill"], row["action"], asks, close))
        self._commands, self.private_first_words = commands, frozenset(private)

    def spoken_words(self) -> list[str]:
        """What the enabled commands' phrases say, for the speech hint."""
        return list(dict.fromkeys(phrases.without_slots(c.phrase) for c in self._commands))

    def validate(self, phrase: str, params: Sequence[str]) -> str | None:
        """Why the phrase is refused, or None."""
        return phrases.validate(phrase, params, self._phrase_chars)

    def similar(self, phrase: str, *, ignore: str | None = None) -> str | None:
        """An existing phrase at or above the match cutoff, for the editor's warning.

        Only the fixed words are compared: a shared `{text}` does not make two phrases alike.
        `ignore`: the phrase being edited, which is not a warning against itself.
        """

        def said(parsed: phrases.Phrase) -> str:
            return " ".join(word for group in parsed.fixed for word in group)

        words_of_new = said(phrases.parse(phrase))
        score, found = max(
            ((fuzz.ratio(words_of_new, said(c.parsed)), c.phrase) for c in self._commands if c.phrase != ignore),
            default=(0.0, None),
        )
        return found if score >= self._config.cutoff else None

    def owner(self, phrase: str) -> tuple[str, str] | None:
        """The skill and action behind a suggested phrase."""
        return next(((c.skill, c.action) for c in self._commands if c.phrase == phrase), None)

    def match(self, text: str, now: datetime, *, spoken: bool = False) -> Match | Suggestion | BadArgs | None:
        """`spoken`: the words came from speech to text (D-067)."""
        said = words(text)
        if not said:
            return None
        found = self._best(self._commands, said, text, now)
        if spoken and not isinstance(found, Match | BadArgs):  # the words as heard come first
            return self._misheard(said, text, now) or found
        return found

    def _misheard(self, said: list[Word], text: str, now: datetime) -> Match | BadArgs | None:
        """The command that asks first and starts with the word speech to text is known to lose."""
        first = said[0].norm
        meant = _MISHEARD.get(first)
        if meant is None or (first in _ORDINARY_STARTS and len(said) > 1 and said[1].norm in _ORDINARY_NEXT):
            return None
        asking = [c for c in self._commands if c.asks and c.parsed.fixed[0][:1] == (meant,)]
        found = self._best(asking, [replace(said[0], norm=meant), *said[1:]], text, now)
        return found if isinstance(found, Match | BadArgs) else None

    def _best(
        self, commands: list[_Command], said: list[Word], text: str, now: datetime
    ) -> Match | Suggestion | BadArgs | None:
        ranked = sorted(
            ((scoring.best(c.parsed, said, text, now), c) for c in commands),
            key=lambda pair: (
                pair[0].eligible,
                pair[0].exact,
                pair[0].fixed_count if pair[0].exact else 0,
                pair[0].score,
                pair[0].fixed_count,
                pair[0].error is None,
            ),
            reverse=True,
        )
        if not ranked:
            return None
        top, command = ranked[0]
        if top.eligible and top.score >= self._config.cutoff and not self._contested(ranked):
            if top.error:
                return BadArgs(command.skill, command.action, command.phrase, top.error)
            return Match(command.skill, command.action, top.args, command.phrase, top.score)
        closest, command = max(ranked, key=lambda pair: (pair[0].score, pair[0].exact, pair[0].fixed_count))
        if closest.score < self._config.suggest_cutoff:
            return None
        if self._close_enough(closest, command, ranked):
            if closest.error:
                return BadArgs(command.skill, command.action, command.phrase, closest.error)
            return Match(command.skill, command.action, closest.args, command.phrase, closest.score)
        return Suggestion(command.phrase, closest.score)

    def _close_enough(
        self, closest: scoring.Candidate, command: _Command, ranked: list[tuple[scoring.Candidate, _Command]]
    ) -> bool:
        """True when an unclear input may run this command (D-075). With placeholders, only one that asks first and
        whose words of three letters or fewer were all heard: what is saved or switched is never guessed."""
        if not command.close or closest.score < self._config.run_cutoff:
            return False
        if command.parsed.slots and not (command.asks and closest.eligible):
            return False
        action = (command.skill, command.action)
        others = (other.score for other, found in ranked if (found.skill, found.action) != action)
        return closest.score - max(others, default=0.0) >= self._config.run_lead

    def _contested(self, ranked: list[tuple[scoring.Candidate, _Command]]) -> bool:
        """True when another action, or other arguments, come too close to the first."""
        top, winner = ranked[0]
        for other, command in ranked[1:]:
            same = (command.skill, command.action, other.args) == (winner.skill, winner.action, top.args)
            if same or not other.eligible or (other.error and not top.error):  # a reading that works wins
                continue
            if top.exact:
                if other.exact and other.fixed_count == top.fixed_count:
                    return True
            elif top.score - other.score < self._config.margin:
                return True
        return False
