"""`/api/ws`: framing, limits and locking (contracts section 8). The handshake is checked by the middleware."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core import audio, auth, voice
from core.auth import sessions
from core.context import SafeLogger
from core.middleware import COOKIE
from core.pipeline import CommandResult, ConfirmationNotFound, Link, locks

router = APIRouter()
MAX_ID = 64
MAX_FRAME_BYTES = 1_048_576  # the server's `--ws-max-size`: a larger message closes the socket (1009)
FAREWELL_SECONDS = 5  # how long saying "Locked." may put off the lock
# Held here so a command keeps running after its connection is gone.
_running: set[asyncio.Task[None]] = set()


@dataclass
class _Clip:
    id: str
    mime: str
    recorded_at: datetime  # when recording began
    shown: str | None  # the question the page was showing when recording began
    data: bytearray = field(default_factory=bytearray)
    dropped: bool = False  # over the limit: the rest is ignored


@dataclass
class _Usage:
    """What all sockets together hold now (BS-25)."""

    sockets: int = 0
    clips: int = 0  # open or being transcribed
    commands: int = 0  # started and not yet answered


def _usage(state: Any) -> _Usage:
    if not hasattr(state, "ws_usage"):
        state.ws_usage = _Usage()
    usage: _Usage = state.ws_usage
    return usage


def _encodable(value: object) -> bool:
    """False for text holding half a surrogate pair, which can be neither stored nor sent back."""
    if isinstance(value, str):
        try:
            value.encode()
        except UnicodeEncodeError:
            return False
    return True


def _shown(message: dict[str, Any]) -> str | None:
    """The id of the question the page says it is showing."""
    shown = message.get("confirm_id")
    return shown if isinstance(shown, str) else None


class _Connection:
    def __init__(self, websocket: WebSocket, session: auth.Session) -> None:
        self._socket = websocket
        self._state = websocket.app.state
        self._limits = self._state.settings.config.limits
        self._log = SafeLogger()
        self._token = websocket.cookies.get(COOKIE)
        self._session = session
        self._link = Link()  # a question asked here ends with this connection (D-064)
        self._sending = asyncio.Lock()
        self._closed = False
        self._clip: _Clip | None = None
        self._clip_deadline: asyncio.TimerHandle | None = None
        self._usage = _usage(self._state)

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
            self._drop_clip()
            # Its own task, so that it follows the inputs already started and a cancelled socket cannot lose it.
            self._run(self._state.pipeline.disconnected(self._link))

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

    async def _refuse(self, id: str, message: str, code: str = "bad_request") -> None:
        """An error for a typed text or a tap, which also drops the pending question (contracts section 6)."""
        # Started before anything is awaited, so that it takes effect in the order the messages arrived.
        order = self._state.pipeline.stamp(self._session)
        dropped = self._run(self._state.pipeline.refuse(self._session, order=order))
        await self._error(id, message, code)
        await dropped

    async def _text(self, text: str) -> None:
        if len(text) > MAX_FRAME_BYTES:  # a server started without the flag
            await self._refuse("", "That is too large.", "too_large")
            return
        try:
            message = json.loads(text)
        except (ValueError, RecursionError):
            message = None
        if not isinstance(message, dict):
            # An escaped emoji takes twelve characters, so no message within the text limit is longer than this.
            if len(text) > 12 * self._limits.text_chars + 1000:
                await self._refuse("", "That is too large.", "too_large")
            else:
                await self._error("", "Not a message.")
            return
        if message.get("type") == "ping":
            await self._send({"type": "pong"})
            return
        # A text or a tap that is refused drops the question; what concerns a clip does not.
        error = self._refuse if message.get("type") in ("text", "confirm") else self._error
        id = message.get("id")
        if not isinstance(id, str) or len(id) > MAX_ID or not _encodable(id):
            await error("", "The message needs an id.")
            return
        if not all(map(_encodable, message.values())):
            await error(id, "That is not readable text.")
            return
        match message:
            case {"type": "text", "text": str(said)}:
                await self._typed(id, said, _shown(message))
            case {"type": "confirm", "confirm_id": str(confirm_id), "answer": "yes" | "no" as answer}:
                pipeline = self._state.pipeline
                order = pipeline.stamp(self._session)
                await self._start(
                    id,
                    lambda: pipeline.answer(confirm_id, answer == "yes", session=self._session, order=order),
                    error,
                )
            case {"type": "clip.start", "mime": str(mime), "source": "phone" | "laptop"}:
                await self._clip_start(id, mime, _shown(message))
            case {"type": "clip.end"}:
                await self._clip_end(id)
            case {"type": "clip.cancel"}:
                if self._clip and self._clip.id == id:
                    self._drop_clip()
            case _:
                await error(id, "Not a message.")

    async def _typed(self, id: str, said: str, shown: str | None) -> None:
        if len(said) > self._limits.text_chars:
            await self._refuse(id, "That is too long.", "too_large")
            return
        pipeline = self._state.pipeline
        order = pipeline.stamp(self._session)
        await self._start(
            id,
            lambda: pipeline.run_text(
                said, source="typed", session=self._session, link=self._link, order=order, shown=shown
            ),
            self._refuse,
        )

    async def _clip_start(self, id: str, mime: str, shown: str | None) -> None:
        if self._clip:
            await self._error(id, "One clip at a time.")
        elif audio.container(mime) is None:
            await self._error(id, "That kind of audio is not accepted.")
        elif self._usage.clips >= self._limits.open_clips:
            await self._error(id, "Jarvis is busy. Try again.")
        else:
            self._usage.clips += 1
            self._clip = _Clip(id, mime, self._state.clock.utcnow(), shown)
            loop = asyncio.get_running_loop()
            self._clip_deadline = loop.call_later(self._limits.clip_open_seconds, self._expire_clip)

    async def _clip_end(self, id: str) -> None:
        clip = self._clip
        if not clip or clip.id != id:
            await self._error(id, "No such clip.")
            return
        if clip.dropped:
            self._drop_clip()
            return
        self._take_clip()
        gateway: voice.VoiceGateway = self._state.voice
        held = [bytes(clip.data)]  # popped, so that the audio is freed once it is transcribed
        mime, recorded_at, shown, usage = clip.mime, clip.recorded_at, clip.shown, self._usage
        # The clip is given now, so what is sent while it is transcribed is newer than it (D-068).
        order = self._state.pipeline.stamp(self._session)

        async def transcribe() -> CommandResult:
            try:
                return await gateway.clip(
                    held.pop(), mime, self._session, recorded_at, link=self._link, order=order, shown=shown
                )
            finally:
                usage.clips -= 1

        if not await self._start(id, transcribe, self._error):
            usage.clips -= 1

    def _take_clip(self) -> None:
        """No longer open. Its place in the count is the caller's to give back."""
        self._clip = None
        if self._clip_deadline:
            self._clip_deadline.cancel()

    def _drop_clip(self) -> None:
        if self._clip:
            self._take_clip()
            self._usage.clips -= 1

    def _expire_clip(self) -> None:
        clip = self._clip
        if clip:
            self._drop_clip()
            if not clip.dropped:  # a dropped one has had its answer
                self._run(self._error(clip.id, "That recording took too long."))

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

    async def _start(
        self, id: str, command: Callable[[], Awaitable[CommandResult]], busy: Callable[[str, str], Awaitable[None]]
    ) -> bool:
        """Run it beside the receive loop, so pings and locking carry on. False when too many are waiting."""
        usage = self._usage
        if usage.commands >= self._limits.pending_commands:
            await busy(id, "Jarvis is busy. Try again.")
            return False
        usage.commands += 1

        def answered(_: asyncio.Task[None]) -> None:
            usage.commands -= 1

        self._run(self._reply(id, command)).add_done_callback(answered)
        return True

    def _run(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        _running.add(task)
        task.add_done_callback(_running.discard)
        return task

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
        if locks(result):
            await self._lock_after(id, result)
        else:
            await self._speak(id, result)

    async def _lock_after(self, id: str, result: CommandResult) -> None:
        """Say so while the session still lets something be sent, then end it."""
        try:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._speak(id, result), FAREWELL_SECONDS)
        finally:
            await sessions.end(self._state.db, self._session.id)
            self._state.enrolments.pop(self._session.id, None)
            async with self._sending:
                await self._lock()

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
    usage = _usage(websocket.app.state)
    if usage.sockets >= websocket.app.state.settings.config.limits.sockets:
        await websocket.accept()
        await websocket.close(1013)  # try again later
        return
    usage.sockets += 1
    try:
        await _Connection(websocket, websocket.state.session).serve()
    finally:
        usage.sockets -= 1
