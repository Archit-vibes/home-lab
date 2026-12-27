"""Entry point: `uvicorn core.main:build_app --factory --http core.main:Connections` (see the Dockerfile)."""

import asyncio
import socket
import sys

from fastapi import FastAPI
from h11 import Request
from uvicorn.protocols.http.h11_impl import H11Protocol

from core import auth, voice
from core.app import create_app
from core.config import LimitsConfig, Settings, load_settings
from core.logs import configure_logging
from core.models import Models
from core.peers import is_local_peer

LOCAL_SPARE = 8  # connections kept for this machine, so that the health check gets in when others are full
# The kernel's send buffer for each connection. Bounded, so that what a client leaves unread soon shows in our own
# buffer, and so that a slow reader is seen to take data: Linux lets a buffer it sizes itself grow to megabytes.
SEND_BUFFER = 262_144
# A WebSocket's messages wait until its buffer is nearly empty, but pongs do not: a client that sends pings and never
# reads would fill memory (BS-37). Far above the largest message sent, a sentence of speech.
SOCKET_BACKLOG = 4_194_304

if sys.platform == "linux":
    import fcntl
    import termios

    def _unacknowledged(sock: socket.socket) -> int:
        """Of what the kernel took from us, how much the client's machine has not confirmed."""
        try:
            return int.from_bytes(fcntl.ioctl(sock.fileno(), termios.TIOCOUTQ, bytes(4)), sys.byteorder)
        except (OSError, ValueError):  # the socket is closed
            return 0

else:

    def _unacknowledged(sock: socket.socket) -> int:
        return 0  # it cannot be asked here: only our own buffer is watched


class _SendWatch:
    """Cuts a connection whose client takes nothing of what is waiting for it for `seconds` (BS-33).

    `transport.close()` waits for the write buffer to empty, so it can wait for ever: only `abort()` frees the
    connection. It watches the transport, not the protocol, so it carries on when the connection becomes a
    WebSocket, and it ends by itself once the transport is closed.

    The kernel takes more from our buffer only in large steps, too far apart to show that a slow reader is reading
    (BS-36), so what it still holds counts as waiting too. The client's machine confirms that in steps as well, of up
    to 64 KiB (6 s at 10 kB/s), so the cut comes a quarter later than `seconds`, never sooner.
    """

    def __init__(self, transport: asyncio.Transport, loop: asyncio.AbstractEventLoop, seconds: float) -> None:
        self._transport = transport
        self._socket: socket.socket | None = transport.get_extra_info("socket")
        self.backlog: int | None = None  # if set, the most that may be waiting when something more is written
        self._cut = False
        self._loop = loop
        self._seconds = seconds
        self._written = 0
        self._taken = 0  # of what was written, how much has left our buffer
        self._waiting = False
        self._since = loop.time()  # when the client was last seen to take something, or had nothing to take
        write = transport.write

        def counted(data: bytes | bytearray | memoryview) -> None:
            if self.backlog is not None and transport.get_write_buffer_size() > self.backlog:
                self._cut = True
                transport.abort()
            if self._cut:
                return  # writing to an aborted transport only fills the log
            self._written += len(data)
            write(data)

        transport.write = counted  # type: ignore[method-assign]
        self._timer = loop.call_later(seconds / 4, self._check)

    def cancel(self) -> None:
        self._timer.cancel()

    def _check(self) -> None:
        waiting = self._transport.get_write_buffer_size()
        if self._socket is not None:
            waiting += _unacknowledged(self._socket)
        taken = self._written - waiting
        now = self._loop.time()
        if not waiting or not self._waiting or taken > self._taken:
            self._since = now
        elif now - self._since >= self._seconds * 1.25:
            self._transport.abort()
            return
        self._waiting, self._taken = bool(waiting), taken
        if waiting or not self._transport.is_closing():
            self._timer = self._loop.call_later(self._seconds / 4, self._check)


class Connections(H11Protocol):
    """uvicorn's HTTP protocol with a cap on open connections, a deadline for request headers (BS-25) and one
    for reading what was sent (BS-33).

    uvicorn's own `--limit-concurrency` answers 503 to the health check too and never closes a connection that
    sends nothing.
    """

    limits = LimitsConfig()  # `build_app` puts the configured ones here
    _deadline: asyncio.TimerHandle | None = None
    _send_watch: _SendWatch | None = None

    def connection_made(self, transport: asyncio.Transport) -> None:  # type: ignore[override]
        super().connection_made(transport)
        spare = LOCAL_SPARE if self.client and is_local_peer(self.client[0], None) else 0
        if len(self.connections) > self.limits.connections + spare:
            self.connections.discard(self)
            transport.abort()
            return
        if (raw := transport.get_extra_info("socket")) is not None:
            raw.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SEND_BUFFER)
        self._send_watch = _SendWatch(transport, self.loop, self.limits.send_seconds)
        self._arm()

    def data_received(self, data: bytes) -> None:
        super().data_received(data)
        if self.transport.get_protocol() is self:  # not handed over to a WebSocket
            self._settle()

    def on_response_complete(self) -> None:
        super().on_response_complete()
        self._settle()

    def handle_websocket_upgrade(self, event: Request) -> None:
        self._disarm()
        if self._send_watch:
            self._send_watch.backlog = SOCKET_BACKLOG
        super().handle_websocket_upgrade(event)

    def connection_lost(self, exc: Exception | None) -> None:
        self._disarm()
        if self._send_watch:
            self._send_watch.cancel()
        super().connection_lost(exc)

    def _settle(self) -> None:
        """A deadline runs whenever the next request's headers are awaited, and is never pushed back by a trickle."""
        answering = self.cycle is not None and not self.cycle.response_complete
        if answering or self.transport.is_closing():
            self._disarm()
        else:
            self._arm()

    def _arm(self) -> None:
        if self._deadline is None:
            self._deadline = self.loop.call_later(self.limits.header_seconds, self.transport.close)

    def _disarm(self) -> None:
        if self._deadline is not None:
            self._deadline.cancel()
            self._deadline = None


def load_models(settings: Settings) -> Models:
    stt, synth = voice.load_models(settings)
    speaker, face = auth.load_models(settings)
    return Models(stt=stt, speaker=speaker, face=face, synth=synth)


def build_app() -> FastAPI:
    configure_logging()  # before the models load, or what they log is lost (AC-19)
    settings = load_settings()
    Connections.limits = settings.config.limits
    return create_app(settings, load_models(settings))
