"""The `commands` table: built-in phrases are inserted once, so edits and deletions stay (D-013)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from sqlite3 import Row

from core.context import SafeLogger
from core.db import Database, Transaction
from core.matcher.phrases import Phrase, parse
from core.skills.loader import Skill

_INSERT = "INSERT INTO commands (phrase, phrase_key, skill, action, enabled, seed_key) VALUES (?, ?, ?, ?, ?, ?)"
_REPOINT = "UPDATE commands SET phrase = ?, action = ?, seed_key = ? WHERE id = ?"
_LIVE = "SELECT id, phrase, phrase_key, skill, action, enabled, seed_key FROM commands WHERE deleted = 0 ORDER BY id"
_DELETED = "SELECT seed_key FROM commands WHERE deleted = 1 AND skill = ?"
LIVE_PHRASES = "SELECT phrase FROM commands WHERE deleted = 0"


def _seed_key(skill: str, action: str, phrase_key: str) -> str:
    return f"{skill}.{action}:{phrase_key}"


def _untouched(row: Row) -> bool:
    """A built-in phrase whose words are as the skill shipped them."""
    return bool(row["seed_key"] == _seed_key(row["skill"], row["action"], row["phrase_key"]))


def _fits(row: Row, skill: Skill) -> bool:
    """False when the skill no longer has the row's action, or the action has other placeholders."""
    action = skill.manifest.actions.get(row["action"])
    return action is not None and sorted(parse(row["phrase_key"]).slots) == sorted(action.params)


async def _deleted(transaction: Transaction, skill: str, parsed: Phrase) -> bool:
    """True when the user deleted a built-in of this skill that shipped with these words (BL-46).

    The words are those in `seed_key`, as shipped, whatever the user changed the row to before deleting it.
    """
    rows = await transaction.fetch_all(_DELETED, (skill,))
    return any(parse(row["seed_key"].partition(":")[2]).fixed == parsed.fixed for row in rows)


async def seed(db: Database, skills: Sequence[Skill], log: SafeLogger) -> None:
    """Insert the built-in phrases that are new.

    A row that no longer fits its action takes no words from the same skill's replacement, which is off when that
    row was (BL-43). Where both have the very same key, an untouched built-in row is pointed at the new action; a
    row holding the user's own words is left alone and the built-in is skipped. Words the user deleted stay
    deleted when the skill renames their action or a placeholder.
    """
    async with db.transaction() as transaction:
        for skill in skills:
            for name, action in skill.manifest.actions.items():
                for phrase in action.phrases:
                    parsed = parse(phrase)
                    key = parsed.key
                    seed_key = _seed_key(skill.name, name, key)
                    if await transaction.fetch_one("SELECT 1 FROM commands WHERE seed_key = ?", (seed_key,)):
                        continue
                    # Read afresh: the rows change as phrases are added.
                    rows = await transaction.fetch_all(_LIVE)
                    same = [row for row in rows if parse(row["phrase_key"]).fixed == parsed.fixed]
                    if not same and await _deleted(transaction, skill.name, parsed):
                        continue
                    stale = [row for row in same if row["skill"] == skill.name and not _fits(row, skill)]
                    in_the_way = next((row for row in stale if row["phrase_key"] == key), None)
                    if len(stale) < len(same) or (in_the_way and not _untouched(in_the_way)):
                        log.warning("built_in_phrase_taken", skill=skill.name, action=name)
                    elif in_the_way:
                        await transaction.execute(_REPOINT, (phrase, name, seed_key, in_the_way["id"]))
                    else:
                        enabled = stale[-1]["enabled"] if stale else 1
                        await transaction.execute(_INSERT, (phrase, key, skill.name, name, enabled, seed_key))


def first_words_of(phrases: Iterable[str]) -> set[str]:
    """The first fixed word of each phrase."""
    return {word for phrase in phrases for word in parse(phrase).fixed[0][:1]}


async def first_words(db: Database) -> set[str]:
    """Of every stored phrase: no new personality may be called by one (R-062)."""
    return first_words_of(row["phrase"] for row in await db.fetch_all(LIVE_PHRASES))
