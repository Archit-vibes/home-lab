"""Mail: the senders and subjects of the newest unread messages in the inbox. Read only."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

from core.context import Context
from core.skills.api import Reply, SkillError
from integrations.google import one_line
from integrations.google.accounts import NONE_YET, Account, find, load, unknown
from integrations.google.client import Google, GoogleError
from integrations.google.mail import unread as read_unread

DEFAULT_LISTED = 5
MAX_LISTED = 20
SUMMARY = "Read unread mail."


def check_config(config: Mapping[str, Any]) -> str | None:
    count = config.get("max_listed", DEFAULT_LISTED)
    if type(count) is int and 0 < count <= MAX_LISTED:
        return None
    return f"max_listed must be a whole number from 1 to {MAX_LISTED}."


async def _accounts(ctx: Context) -> list[Account]:
    found = await load(ctx.db, ctx.settings)
    if not found:
        raise SkillError(NONE_YET, summary=SUMMARY)
    return found


async def _read(ctx: Context, account: Account, *, named: bool) -> str:
    """One account's unread mail. `named`: say which account it is."""
    google = Google(ctx.http, ctx.settings, ctx.clock, account)
    inbox = f"your {account.name} inbox" if named else "your inbox"
    found = await read_unread(google, ctx.config.get("max_listed", DEFAULT_LISTED))
    if not found.total and not found.newest:
        return f"You have no unread mail in {inbox}."
    total = max(found.total, len(found.newest))
    heading = f"You have {total} unread {'email' if total == 1 else 'emails'} in {inbox}."
    if total > len(found.newest) > 0:
        heading += f" The newest {len(found.newest)} are:"
    lines = [
        f"From {one_line(mail.sender, 80) or 'an unknown sender'}: {one_line(mail.subject) or '(no subject)'}"
        for mail in found.newest
    ]
    return "\n".join([heading, *lines])


def _failed(ctx: Context, account: Account, error: GoogleError, *, named: bool) -> str:
    ctx.log.warning("google_failed", skill="mail", error_type=type(error).__name__)
    return f"For {account.name}: {error}" if named else str(error)


async def _one(ctx: Context, account: Account, *, named: bool) -> Reply:
    try:
        return Reply(await _read(ctx, account, named=named), summary=SUMMARY)
    except GoogleError as exc:
        raise SkillError(_failed(ctx, account, exc, named=named), summary=SUMMARY) from exc


async def unread(ctx: Context) -> Reply:
    found = await _accounts(ctx)
    return await _one(ctx, found[0], named=len(found) > 1)


async def unread_from(ctx: Context, account: str) -> Reply:
    found = await _accounts(ctx)
    meant = find(found, account)
    if meant is None:
        raise SkillError(unknown(found, account), summary=SUMMARY)
    return await _one(ctx, meant, named=len(found) > 1)


async def unread_all(ctx: Context) -> Reply:
    found = await _accounts(ctx)
    named = len(found) > 1
    read = await asyncio.gather(*(_read(ctx, one, named=named) for one in found), return_exceptions=True)
    parts, failed = [], 0
    for account, result in zip(found, read, strict=True):
        if isinstance(result, GoogleError):  # the others are still read
            parts.append(_failed(ctx, account, result, named=named))
            failed += 1
        elif isinstance(result, BaseException):
            raise result
        else:
            parts.append(result)
    if failed == len(found):
        raise SkillError("\n".join(parts), summary=SUMMARY)
    return Reply("\n".join(parts), summary=SUMMARY)


async def hint_words(ctx: Context) -> list[str]:
    found = await load(ctx.db, ctx.settings)
    return [word for one in found for word in (one.name, *one.also)] if len(found) > 1 else []
