"""`/api/ws`: framing, limits and locking (contracts section 8). The handshake is checked by the middleware."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core import audio, auth, voice
from core.context import SafeLogger
from core.middleware import COOKIE
from core.pipeline import CommandResult, ConfirmationNotFound

router = APIRouter()
MAX_ID = 64
# Held here so a command keeps running after its connection is gone.
_running: set[asyncio.Task[None]] = set()


@dataclass
class _Clip:
    id: str
    mime: str
    recorded_at: datetime  # when recording began
    data: bytearray = field(default_factory=bytearray)
    dropped: bool = False  # over the limit: the rest is ignored


class _Connection:
    def __init__(self, websocket: WebSocket, session: auth.Session) -> None:
        self._socket = websocket
        self._state = websocket.app.state
        self._limits = self._state.settings.config.limits
        self._log = SafeLogger()
        self._token = websocket.cookies.get(COOKIE)
        self._session = session
        self._sending = asyncio.Lock()
        self._closed = False
        self._clip: _Clip | None = None

    async def serve(self) -> None:
        await self._socket.accept()
        watch = asyncio.create_task(self._watch_expiry())
        try:
            while True:
                message = await self._socket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if self._closed or not await self._check_session():
                    continue
                if (text := message.get("text")) is not None:
                    await self._text(text)
                else:
                    await self._binary(message.get("bytes") or b"")
        finally:
            self._closed = True
            watch.cancel()

    async def _check_session(self) -> bool:
        """Ask again; lock the page when the session is gone."""
        session = await auth.authenticate(self._token)
        if session is None:
            async with self._sending:
                await self._lock()
            return False
        self._session = session
        return True

    async def _lock(self) -> None:
        """The last thing this socket sends. Call with the send lock held."""
        if self._closed:
            return
        self._closed = True
        try:
            await self._socket.send_json({"type": "locked"})
            await self._socket.close(4401)
        except (WebSocketDisconnect, RuntimeError):
            pass  # already gone

    async def _watch_expiry(self) -> None:
        while await self._check_session() and self._session.expires_at:
            left = (self._session.expires_at - self._state.clock.utcnow()).total_seconds()
            await asyncio.sleep(max(left, 0.05))

    async def _send(self, message: dict[str, Any], data: bytes | None = None) -> None:
        """A message, and the binary frame that belongs to it, kept together."""
        async with self._sending:
            if self._closed:
                return
            if await auth.authenticate(self._token) is None:
                await self._lock()
                return
            try:
                await self._socket.send_json(message)
                if data is not None:
                    await self._socket.send_bytes(data)
            except (WebSocketDisconnect, RuntimeError):
                self._closed = True

    async def _error(self, id: str, message: str, code: str = "bad_request") -> None:
        await self._send({"type": "error", "id": id, "code": code, "message": message})

    async def _text(self, text: str) -> None:
        # A JSON escape takes at most six characters, so anything longer cannot be within the limit.
        if len(text) > 6 * self._limits.text_chars + 1000:
            await self._error("", "That is too large.", "too_large")
            return
        try:
            message = json.loads(text)
        except (ValueError, RecursionError):
            message = None
        if not isinstance(message, dict):
            await self._error("", "Not a message.")
            return
        if message.get("type") == "ping":
            await self._send({"type": "pong"})
            return
        id = message.get("id")
        if not isinstance(id, str) or len(id) > MAX_ID:
            await self._error("", "The message needs an id.")
            return
        match message:
            case {"type": "text", "text": str(said)}:
                await self._typed(id, said)
            case {"type": "confirm", "confirm_id": str(confirm_id), "answer": "yes" | "no" as answer}:
                pipeline = self._state.pipeline
                self._start(id, lambda: pipeline.answer(confirm_id, answer == "yes", session=self._session))
            case {"type": "clip.start", "mime": str(mime), "source": "phone" | "laptop"}:
                await self._clip_start(id, mime)
            case {"type": "clip.end"}:
                await self._clip_end(id)
            case {"type": "clip.cancel"}:
                if self._clip and self._clip.id == id:
                    self._clip = None
            case _:
                await self._error(id, "Not a message.")

    async def _typed(self, id: str, said: str) -> None:
        if len(said) > self._limits.text_chars:
            await self._error(id, "That is too long.", "too_large")
            return
        pipeline = self._state.pipeline
        self._start(id, lambda: pipeline.run_text(said, source="typed", session=self._session))

    async def _clip_start(self, id: str, mime: str) -> None:
        if self._clip:
            await self._error(id, "One clip at a time.")
        elif audio.container(mime) is None:
            await self._error(id, "That kind of audio is not accepted.")
        else:
            self._clip = _Clip(id, mime, self._state.clock.utcnow())

    async def _clip_end(self, id: str) -> None:
        clip = self._clip
        if not clip or clip.id != id:
            await self._error(id, "No such clip.")
            return
        self._clip = None
        if not clip.dropped:
            gateway: voice.VoiceGateway = self._state.voice
            data = bytes(clip.data)
            self._start(id, lambda: gateway.clip(data, clip.mime, self._session, clip.recorded_at))

    async def _binary(self, data: bytes) -> None:
        clip = self._clip
        if not clip:
            await self._error("", "No clip is open.")
        elif not clip.dropped:
            clip.data += data
            if len(clip.data) > self._limits.clip_bytes:
                clip.dropped = True
                clip.data.clear()
                await self._error(clip.id, "That clip is too large.", "too_large")

    def _start(self, id: str, command: Callable[[], Awaitable[CommandResult]]) -> None:
        """Run it beside the receive loop, so pings and locking carry on."""
        task = asyncio.create_task(self._reply(id, command))
        _running.add(task)
        task.add_done_callback(_running.discard)

    async def _reply(self, id: str, command: Callable[[], Awaitable[CommandResult]]) -> None:
        try:
            result = await command()
            if result.status != "rejected" and result.touches:
                await auth.touch(self._session)
        except voice.ClipError as exc:
            await self._error(id, exc.message, exc.code)
            return
        except ConfirmationNotFound:
            await self._error(id, "That question has expired.")
            return
        except Exception as exc:
            self._log.exception("command_failed", exc)
            await self._error(id, "Something went wrong.")
            return
        await self._send({"type": "result", "id": id, **result.to_json()})
        await self._speak(id, result)

    async def _speak(self, id: str, result: CommandResult) -> None:
        sent = 0
        ok = True

        async def send_audio(seq: int, filler: bool, wav: bytes) -> None:
            nonlocal sent
            sent += 1
            header = {"type": "audio", "id": id, "seq": seq, "filler": filler, "mime": "audio/wav"}
            await self._send(header, wav)

        try:
            await self._state.voice.speak(result, send_audio)
        except Exception as exc:
            self._log.exception("speech_failed", exc)
            ok = False
        if sent or not ok:
            await self._send({"type": "audio.end", "id": id, "ok": ok})


@router.websocket("/ws")
async def socket(websocket: WebSocket) -> None:
    if not websocket.app.state.ready:
        await websocket.accept()
        await websocket.close(1011)
        return
    await _Connection(websocket, websocket.state.session).serve()
