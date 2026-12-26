"""History, the command editor and stats, under `/api` (contracts sections 7 and 14)."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from sqlite3 import Row
from typing import Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict
from starlette.datastructures import State

from core.dashboard import LAST_BACKUP, stats
from core.db import Transaction
from core.errors import ApiError
from core.matcher.phrases import Phrase, parse
from core.text import encodable, normalize

router = APIRouter()

_COLUMNS = "id, phrase, skill, action, enabled, seed_key"
_LIVE = f"SELECT {_COLUMNS} FROM commands WHERE deleted = 0 ORDER BY id"
_ONE = f"SELECT {_COLUMNS} FROM commands WHERE deleted = 0 AND id = ?"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NewCommand(_Body):
    phrase: str
    skill: str
    action: str


class Change(_Body):
    phrase: str | None = None
    enabled: bool | None = None


@router.get("/history")
async def history(request: Request, limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
    rows = await request.app.state.db.fetch_all(
        "SELECT id, heard_text, action, result, status, source, created_at FROM history ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    return {"items": [dict(row) for row in rows]}


@router.get("/actions")
async def actions(request: Request) -> dict[str, Any]:
    keys = ("skill", "action", "params", "available", "reason")
    return {"items": [{key: getattr(info, key) for key in keys} for info in request.app.state.skills.actions()]}


def _item(state: State, row: Row) -> dict[str, Any]:
    skill, action = row["skill"], row["action"]
    params = state.skills.params(skill, action)
    available = (
        params is not None and not state.skills.missing(skill) and not state.matcher.validate(row["phrase"], params)
    )
    return {
        "id": row["id"],
        "phrase": row["phrase"],
        "skill": skill,
        "action": action,
        "enabled": bool(row["enabled"]),
        "builtin": row["seed_key"] is not None,
        "available": available,
    }


def _checked(state: State, phrase: str, skill: str, action: str) -> tuple[str, Phrase]:
    """The phrase as it will be stored, and its parts. Refuses what may not be saved (R-022)."""
    params = state.skills.params(skill, action)
    if params is None:
        raise ApiError("bad_request", "There is no such action.")
    if encodable(phrase) != phrase:
        raise ApiError("bad_request", "That phrase has a broken character in it.")
    phrase = phrase.strip()
    if reason := state.matcher.validate(phrase, params):
        raise ApiError("bad_request", reason)
    parsed = parse(phrase)
    for personality in state.personalities.all():
        for name in (personality.name, *personality.also_heard_as):
            wanted = tuple(normalize(name).split())
            if parsed.fixed[0][: len(wanted)] == wanted:
                raise ApiError("bad_request", f"A phrase cannot start with the name {personality.name}.")
    if parsed.key in ("yes", "no"):
        raise ApiError("bad_request", "Yes and no are kept for answering questions.")
    return phrase, parsed


async def _refuse_duplicate(transaction: Transaction, parsed: Phrase, own_id: int | None = None) -> None:
    """The rule of `core/commands.py`: the same words with placeholders in the same places, whatever their names."""
    for row in await transaction.fetch_all(_LIVE):
        if row["id"] != own_id and parse(row["phrase"]).fixed == parsed.fixed:
            raise ApiError("conflict", f"“{row['phrase']}” already uses these words.")


def _warning(close: str | None) -> str | None:
    return f"Close to “{close}”" if close else None


async def _saved(state: State, command_id: int, close: str | None) -> dict[str, Any]:
    await state.matcher.reload()
    row = await state.db.fetch_one(_ONE, (command_id,))
    if row is None:  # deleted while this was being saved
        raise ApiError("not_found", "No such phrase.")
    return {"item": _item(state, row), "warning": _warning(close)}


@router.get("/commands")
async def commands(request: Request) -> dict[str, Any]:
    state = request.app.state
    return {"items": [_item(state, row) for row in await state.db.fetch_all(_LIVE)]}


@router.post("/commands")
async def add_command(body: NewCommand, request: Request) -> dict[str, Any]:
    state = request.app.state
    phrase, parsed = _checked(state, body.phrase, body.skill, body.action)
    async with state.db.transaction() as transaction:
        await _refuse_duplicate(transaction, parsed)
        close = state.matcher.similar(phrase)
        command_id = await transaction.execute(
            "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES (?, ?, ?, ?)",
            (phrase, parsed.key, body.skill, body.action),
        )
    return await _saved(state, command_id, close)


@router.patch("/commands/{command_id}")
async def change_command(command_id: int, body: Change, request: Request) -> dict[str, Any]:
    state = request.app.state
    if body.phrase is None and body.enabled is None:
        raise ApiError("bad_request", "There is nothing to change.")
    close = None
    async with state.db.transaction() as transaction:
        row = await transaction.fetch_one(_ONE, (command_id,))
        if row is None:
            raise ApiError("not_found", "No such phrase.")
        phrase = row["phrase"]
        if body.phrase is not None:
            phrase, parsed = _checked(state, body.phrase, row["skill"], row["action"])
            await _refuse_duplicate(transaction, parsed, command_id)
            await transaction.execute(
                "UPDATE commands SET phrase = ?, phrase_key = ? WHERE id = ?", (phrase, parsed.key, command_id)
            )
        if body.enabled is not None:
            await transaction.execute("UPDATE commands SET enabled = ? WHERE id = ?", (int(body.enabled), command_id))
        if body.phrase is not None or body.enabled:
            close = state.matcher.similar(phrase, ignore=row["phrase"])
    return await _saved(state, command_id, close)


@router.delete("/commands/{command_id}")
async def delete_command(command_id: int, request: Request) -> dict[str, bool]:
    """A built-in phrase stays as a deleted row, so that the next start does not add it again (D-013)."""
    state = request.app.state
    async with state.db.transaction() as transaction:
        row = await transaction.fetch_one(_ONE, (command_id,))
        if row is None:
            raise ApiError("not_found", "No such phrase.")
        if row["seed_key"] is None:
            await transaction.execute("DELETE FROM commands WHERE id = ?", (command_id,))
        else:
            await transaction.execute("UPDATE commands SET deleted = 1 WHERE id = ?", (command_id,))
    await state.matcher.reload()
    return {"deleted": True}


def _last_backup(stored: str | None) -> dict[str, Any] | None:
    """None before the first backup, and for a value that cannot be read."""
    try:
        value = json.loads(stored or "")
        return {"at": str(value["at"]), "ok": value["ok"] is True}
    except (ValueError, TypeError, KeyError):
        return None


@router.get("/stats")
async def read_stats(request: Request) -> dict[str, Any]:
    state = request.app.state
    found = await asyncio.to_thread(stats.read, state.settings.data_dir)
    row = await state.db.fetch_one("SELECT value FROM settings WHERE key = ?", (LAST_BACKUP,))
    return {**asdict(found), "backup": _last_backup(row["value"] if row else None)}
