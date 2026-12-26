"""The `commands` table: built-in phrases are inserted once, so edits and deletions stay (D-013)."""

from __future__ import annotations

from collections.abc import Sequence

from core.context import SafeLogger
from core.db import Database
from core.matcher.phrases import parse
from core.skills.loader import Skill

_INSERT = "INSERT INTO commands (phrase, phrase_key, skill, action, seed_key) VALUES (?, ?, ?, ?, ?)"


async def seed(db: Database, skills: Sequence[Skill], log: SafeLogger) -> None:
    async with db.transaction() as transaction:
        rows = await transaction.fetch_all("SELECT phrase_key FROM commands WHERE deleted = 0")
        taken = {parse(row["phrase_key"]).fixed for row in rows}
        for skill in skills:
            for name, action in skill.manifest.actions.items():
                for phrase in action.phrases:
                    parsed = parse(phrase)
                    key = parsed.key
                    seed_key = f"{skill.name}.{name}:{key}"
                    if await transaction.fetch_one("SELECT 1 FROM commands WHERE seed_key = ?", (seed_key,)):
                        continue
                    if parsed.fixed in taken:  # the same words, whatever the placeholders are called
                        log.warning("built_in_phrase_taken", skill=skill.name, action=name)
                        continue
                    await transaction.execute(_INSERT, (phrase, key, skill.name, name, seed_key))
                    taken.add(parsed.fixed)


async def first_words(db: Database) -> set[str]:
    """The first fixed word of every phrase: no personality may be called by one."""
    rows = await db.fetch_all("SELECT phrase FROM commands WHERE deleted = 0")
    return {word for row in rows for word in parse(row["phrase"]).fixed[0][:1]}
