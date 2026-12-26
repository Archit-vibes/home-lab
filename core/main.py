"""Entry point: `uvicorn core.main:build_app --factory --http core.main:Connections` (see the Dockerfile)."""

import asyncio

from fastapi import FastAPI
from h11 import Request
from uvicorn.protocols.http.h11_impl import H11Protocol

from core import auth, voice
from core.app import create_app
from core.config import LimitsConfig, Settings, load_settings
from core.models import Models
from core.peers import is_local_peer

LOCAL_SPARE = 8  # connections kept for this machine, so that the health check gets in when others are full


class Connections(H11Protocol):
    """uvicorn's HTTP protocol with a cap on open connections and a deadline for request headers (BS-25).

    uvicorn's own `--limit-concurrency` answers 503 to the health check too and never closes a connection that
    sends nothing.
    """

    limits = LimitsConfig()  # `build_app` puts the configured ones here
    _deadline: asyncio.TimerHandle | None = None

    def connection_made(self, transport: asyncio.Transport) -> None:  # type: ignore[override]
        super().connection_made(transport)
        spare = LOCAL_SPARE if self.client and is_local_peer(self.client[0], None) else 0
        if len(self.connections) > self.limits.connections + spare:
            self.connections.discard(self)
            transport.abort()
            return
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
        super().handle_websocket_upgrade(event)

    def connection_lost(self, exc: Exception | None) -> None:
        self._disarm()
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
    settings = load_settings()
    Connections.limits = settings.config.limits
    return create_app(settings, load_models(settings))
