"""The Accounts page: add, name, choose the default, sign in and remove (D-079).

Nothing here ever returns a client id, a secret, a token or an address.
"""

from __future__ import annotations

import html
import json
import re
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict

from core.context import Context, ServiceError
from core.skills.api import SkillError, skill_context
from core.text import normalize
from integrations.google import signin, tokens
from integrations.google.accounts import ENV_SLOT, Account, key, load
from integrations.google.client import GoogleError

router = APIRouter()
CALLBACK = "/api/skills/google/callback"
SIGN_IN_MINUTES = 10
MAX_ACCOUNTS = 8
MAX_SPOKEN = 5
_NAME = re.compile(r"[a-z0-9]+( [a-z0-9]+){0,2}")
_DAYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "today",
    "tomorrow",
    "noon",
    "midnight",
]
_RESERVED = frozenset({"all", "my", "the", "yes", "no", "account", "default", "google", "unread", "new", *_DAYS})


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NewAccount(_Body):
    name: str
    also: list[str] = []
    client_id: str
    client_secret: str


class Change(_Body):
    name: str | None = None
    also: list[str] | None = None
    default: bool | None = None


@dataclass(frozen=True)
class _SignIn:
    slot: str
    verifier: str
    redirect: str
    expires: datetime


def _item(ctx: Context, account: Account) -> dict[str, Any]:
    return {
        "id": account.slot,
        "name": account.name,
        "also": list(account.also),
        "default": account.default,
        "signed_in": account.signed_in(ctx.settings),
        "from_env": account.slot == ENV_SLOT,
    }


async def _one(ctx: Context, slot: str) -> tuple[Account, list[Account]]:
    found = await load(ctx.db, ctx.settings)
    account = next((one for one in found if one.slot == slot), None)
    if account is None:
        raise SkillError("There is no such account.")
    return account, [one for one in found if one.slot != slot]


async def _taken_words(ctx: Context, request: Request) -> set[str]:
    """What the commands and the personalities are called."""
    words: set[str] = set(_RESERVED)
    for row in await ctx.db.fetch_all("SELECT phrase FROM commands WHERE deleted = 0 AND enabled = 1"):
        words.update(normalize(re.sub(r"\{[^{}]*\}", " ", row["phrase"])).split())
    for personality in request.app.state.personalities.all():
        for name in (personality.name, *personality.also_heard_as):
            words.update(normalize(name).split())
    return words


async def _names(
    ctx: Context, request: Request, name: str, also: Sequence[str], others: Sequence[Account]
) -> tuple[str, list[str]]:
    """The name and the other spoken names as they are kept, or a refusal."""
    name = normalize(name)
    spoken = list(dict.fromkeys(one for one in (normalize(each) for each in also) if one and one != name))
    if len(spoken) > MAX_SPOKEN:
        raise SkillError(f"Give at most {MAX_SPOKEN} spoken names.")
    used = {key(each): other.name for other in others for each in (other.name, *other.also)}
    words = await _taken_words(ctx, request)
    for one in (name, *spoken):
        if not _NAME.fullmatch(one) or len(one) > 30:
            raise SkillError("A name is one to three words of letters and digits, 30 characters at most.")
        if owner := used.get(key(one)):
            raise SkillError(f"“{one}” already means the account “{owner}”.")
        if clash := next((word for word in one.split() if word in words), None):
            raise SkillError(f"“{clash}” is a word Jarvis already uses. Choose another name.")
    return name, spoken


async def _store(ctx: Context, account: Account, name: str, also: Sequence[str]) -> None:
    await ctx.db.execute(
        "INSERT INTO google_accounts (slot, name, also, is_default) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(slot) DO UPDATE SET name = excluded.name, also = excluded.also",
        (account.slot, name, json.dumps(list(also)), int(account.default)),
    )


@router.get("/accounts")
async def listed(ctx: Context = Depends(skill_context)) -> dict[str, Any]:
    return {"items": [_item(ctx, one) for one in await load(ctx.db, ctx.settings)]}


@router.post("/accounts")
async def add(body: NewAccount, request: Request, ctx: Context = Depends(skill_context)) -> dict[str, Any]:
    found = await load(ctx.db, ctx.settings)
    if len(found) >= MAX_ACCOUNTS:
        raise SkillError(f"At most {MAX_ACCOUNTS} accounts.")
    name, also = await _names(ctx, request, body.name, body.also, found)
    client_id, client_secret = body.client_id.strip(), body.client_secret.strip()
    if not all(0 < len(one) <= 300 and one.isascii() and one.isprintable() for one in (client_id, client_secret)):
        raise SkillError("Paste both the client ID and the client secret.")
    if any(one.client(ctx.settings)[0] == client_id for one in found):
        raise SkillError("Another account has this client ID. Each account needs its own project.")
    account = Account(secrets.token_hex(4), name, tuple(also), default=not found)
    tokens.write(ctx.settings.data_dir, account.client_file, {"client_id": client_id, "client_secret": client_secret})
    await _store(ctx, account, name, also)
    return _item(ctx, account)


@router.patch("/accounts/{slot}")
async def change(slot: str, body: Change, request: Request, ctx: Context = Depends(skill_context)) -> dict[str, Any]:
    account, others = await _one(ctx, slot)
    if body.name is not None or body.also is not None:
        name = account.name if body.name is None else body.name
        also = account.also if body.also is None else body.also
        await _store(ctx, account, *await _names(ctx, request, name, also, others))
    else:
        await _store(ctx, account, account.name, account.also)  # the `.env` account may have no row yet
    if body.default:
        await ctx.db.execute("UPDATE google_accounts SET is_default = (slot = ?)", (slot,))
    return _item(ctx, (await _one(ctx, slot))[0])


@router.delete("/accounts/{slot}")
async def remove(slot: str, ctx: Context = Depends(skill_context)) -> dict[str, bool]:
    """Jarvis's own sign-in and client only. The `.env` account stays listed: its client is in `.env`."""
    account, _ = await _one(ctx, slot)
    (ctx.settings.data_dir / account.token_file).unlink(missing_ok=True)
    if slot != ENV_SLOT:
        (ctx.settings.data_dir / account.client_file).unlink(missing_ok=True)
        await ctx.db.execute("DELETE FROM google_accounts WHERE slot = ?", (slot,))
    return {"removed": True}


def _pending(request: Request) -> dict[str, _SignIn]:
    state = request.app.state
    if not hasattr(state, "google_sign_ins"):
        state.google_sign_ins = {}
    found: dict[str, _SignIn] = state.google_sign_ins
    return found


@router.post("/accounts/{slot}/signin")
async def start(slot: str, request: Request, ctx: Context = Depends(skill_context)) -> dict[str, str]:
    """Where to send the browser. Google can only send it back to the machine it runs on."""
    account, _ = await _one(ctx, slot)
    origin = request.headers.get("origin", "")
    parts = urlsplit(origin)
    if parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost"):
        raise SkillError("Sign in from the machine running Jarvis, or through an SSH tunnel to it.")
    client_id = account.client(ctx.settings)[0]
    if not client_id:
        raise SkillError("This account has no client. Remove it and add it again.")
    pending = _pending(request)
    now = ctx.clock.utcnow()
    for state, one in list(pending.items()):
        if one.expires <= now or one.slot == slot:
            del pending[state]
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    redirect = f"{origin}{CALLBACK}"
    pending[state] = _SignIn(slot, verifier, redirect, now + timedelta(minutes=SIGN_IN_MINUTES))
    return {"url": signin.authorise_url(ctx.settings, client_id, redirect, state, verifier)}


def _page(message: str, status: int = 200) -> HTMLResponse:
    # A link and no redirect: only a click from our own page brings the SameSite=Strict cookie back.
    body = (
        f'<!doctype html><title>Jarvis</title><p>{html.escape(message)}</p><p><a href="/#accounts">Back to Jarvis</a>'
    )
    return HTMLResponse(body, status_code=status, headers={"Referrer-Policy": "no-referrer"})


@router.get("/callback")
async def callback(
    request: Request, state: str = "", code: str = "", ctx: Context = Depends(skill_context)
) -> HTMLResponse:
    """Needs no session (core/middleware.py): everything rests on `state`, which is used once."""
    found = _pending(request).pop(state, None)
    if found is None or found.expires <= ctx.clock.utcnow():
        return _page("This sign-in is not known or has expired. Start it again in Jarvis.", 400)
    if not code:
        return _page("Google did not grant access. Nothing was saved.", 400)
    try:
        account, others = await _one(ctx, found.slot)
        await signin.finish(
            ctx.http,
            ctx.settings,
            ctx.clock,
            account,
            others,
            code=code,
            verifier=found.verifier,
            redirect=found.redirect,
        )
    except ServiceError:
        return _page("I couldn't reach Google. Nothing was saved.", 400)
    except (GoogleError, SkillError) as exc:
        ctx.log.warning("google_sign_in_failed", skill="google", error_type=type(exc).__name__)
        return _page(str(exc), 400)
    return _page(f"Signed in to Google for “{account.name}”.")
