"""Due notices of skills, pushed to open pages, locked ones too (D-078, D-080).

A socket of its own: it takes no input, so it can neither cancel a question nor run anything. A skill takes part
with two functions in its handler: `notices(ctx) -> list[Notice]` (due ones) and `noticed(ctx, id)`.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict
from starlette.datastructures import State

from core import auth
from core.auth import notice_keys
from core.auth.sessions import COOKIE as SESSION_COOKIE
from core.context import SafeLogger, iso_utc
from core.pipeline import CommandResult
from core.skills.api import Notice

router = APIRouter()
PATH = "/api/notices/ws"
LOCKED_KEY = "notices_locked"  # "off": locked pages get nothing; absent: they do
MISSED = timedelta(hours=24)  # an unlocked page is still told of one nobody heard
GRACE = timedelta(seconds=60)  # still counts as "at the moment it is due": a reconnect or a slow look
LOOK_SECONDS = 1.0
PING_SECONDS = 25.0
Mode = Literal["unlocked", "locked"]


async def locked_on(state: State) -> bool:
    row = await state.db.fetch_one("SELECT value FROM settings WHERE key = ?", (LOCKED_KEY,))
    return not row or row["value"] != "off"


class _LockedBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


@router.get("/notices/locked")
async def get_locked(request: Request) -> dict[str, bool]:
    return {"on": await locked_on(request.app.state)}


@router.put("/notices/locked")
async def set_locked(body: _LockedBody, request: Request) -> dict[str, bool]:
    await request.app.state.db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (LOCKED_KEY, "on" if body.on else "off"),
    )
    return {"on": body.on}


async def _due(state: State) -> list[tuple[str, Notice]]:
    found: list[tuple[str, Notice]] = []
    for skill in state.skills.all():
        function = skill.functions.get("notices")
        if function is None or state.skills.missing(skill.name):
            continue
        try:
            context = state.skills.context(skill.name, await state.personalities.active())
            found.extend((skill.name, notice) for notice in await function(context))
        except Exception as exc:
            SafeLogger().exception("notices_failed", exc, skill=skill.name)
    return sorted(found, key=lambda pair: pair[1].due)


async def _noticed(state: State, skill: str, id: int) -> None:
    function = next(one for one in state.skills.all() if one.name == skill).functions.get("noticed")
    if function:
        await function(state.skills.context(skill, await state.personalities.active()), id)


def _wanted(mode: Mode, notice: Notice, now: datetime, opened: datetime) -> bool:
    if not timedelta() <= now - notice.due <= MISSED:
        return False
    if mode == "locked":
        return now - notice.due <= GRACE
    return notice.due >= opened - GRACE or not notice.told


class _Page:
    def __init__(self, websocket: WebSocket) -> None:
        self._socket = websocket
        self._state = websocket.app.state
        self._sent: set[tuple[str, int]] = set()
        self._opened: datetime = self._state.clock.utcnow()

    async def _mode(self) -> Mode | None:
        """Asked before every send: a session ends, a PIN changes, the switch is turned."""
        cookies = self._socket.cookies
        if await auth.authenticate(cookies.get(SESSION_COOKIE)):
            return "unlocked"
        known = await notice_keys.valid(self._state.db, cookies.get(notice_keys.COOKIE))
        return "locked" if known and await locked_on(self._state) else None

    async def _say(self, id: str, text: str) -> None:
        """The active personality's voice. Nothing of it is kept on disk."""

        async def send_audio(seq: int, filler: bool, wav: bytes) -> None:
            if not filler and await self._mode():
                await self._socket.send_json({"type": "audio", "id": id, "mime": "audio/wav"})
                await self._socket.send_bytes(wav)

        personality = await self._state.personalities.active()
        try:
            await self._state.voice.speak(CommandResult("ok", text, personality.id), send_audio)
        except WebSocketDisconnect:
            raise
        except Exception as exc:  # the text is on the screen
            SafeLogger().exception("speech_failed", exc)

    async def look(self) -> bool:
        """Send what has fallen due. False when this browser may get nothing."""
        mode = await self._mode()
        if mode is None:
            return False
        for skill, notice in await _due(self._state):
            key = (skill, notice.id)
            mode = await self._mode()
            if mode is None:
                return False
            if key in self._sent or not _wanted(mode, notice, self._state.clock.utcnow(), self._opened):
                continue
            id = f"{skill}:{notice.id}:{iso_utc(notice.due)}"
            await self._socket.send_json({"type": "notice", "id": id, "text": notice.text})
            self._sent.add(key)
            await _noticed(self._state, skill, notice.id)
            await self._say(id, notice.text)
            await self._socket.send_json({"type": "notice.end", "id": id})  # its audio is queued as one
        return True

    async def serve(self) -> None:
        async def drain() -> None:
            while (await self._socket.receive())["type"] != "websocket.disconnect":
                pass

        gone = asyncio.create_task(drain())
        loop = asyncio.get_running_loop()
        pinged = loop.time()
        try:
            while not gone.done():
                if not await self.look():
                    await self._socket.close(4401)
                    return
                if loop.time() - pinged >= PING_SECONDS:
                    pinged = loop.time()
                    await self._socket.send_json({"type": "ping"})
                await asyncio.wait([gone], timeout=LOOK_SECONDS)
        except (WebSocketDisconnect, RuntimeError):
            pass  # already gone
        finally:
            gone.cancel()
            await asyncio.wait([gone])


@router.websocket("/notices/ws")
async def socket(websocket: WebSocket) -> None:
    """The handshake's origin is checked by the middleware; who may get what is checked here."""
    state: Any = websocket.app.state
    await websocket.accept()
    if not state.ready:
        await websocket.close(1011)
        return
    open_now = getattr(state, "notice_sockets", 0)
    if open_now >= state.settings.config.limits.sockets:
        await websocket.close(1013)
        return
    state.notice_sockets = open_now + 1
    try:
        await _Page(websocket).serve()
    finally:
        state.notice_sockets -= 1
