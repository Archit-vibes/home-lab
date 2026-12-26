"""A fake Home Assistant on a loopback port: the REST calls Jarvis makes, with the failures a test asks for."""

from __future__ import annotations

import contextlib
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

HA_AUTH = "fake-ha-token"


@dataclass
class FakeHomeAssistant:
    states: dict[str, str] = field(default_factory=dict)  # entity id -> state
    names: dict[str, str] = field(default_factory=dict)
    calls: list[tuple[str, str, str | None]] = field(default_factory=list)  # method, path, entity id
    token: str = HA_AUTH
    delay: dict[str, float] = field(default_factory=dict)  # path prefix -> seconds before answering
    fail: dict[str, int] = field(default_factory=dict)  # path prefix -> status code
    body: bytes | None = None  # sent instead of the states
    stuck: set[str] = field(default_factory=set)  # accepts a service call and does not change
    polled: set[str] = field(default_factory=set)  # WiZ entities: asked later, so they report twice
    dead: set[str] = field(default_factory=set)  # WiZ entities whose device no longer answers that question
    reports: dict[str, int] = field(default_factory=dict)
    _asked: set[str] = field(default_factory=set)
    lag: int = 0  # reads of the old state before a change shows
    url: str = ""
    closing: threading.Event = field(default_factory=threading.Event)
    _pending: dict[str, tuple[int, str]] = field(default_factory=dict)

    def add(self, entity_id: str, state: str = "off", name: str | None = None) -> None:
        self.states[entity_id] = state
        self.names[entity_id] = name or entity_id.split(".")[1].replace("_", " ")

    def services(self) -> list[tuple[str, str | None]]:
        """The switching calls made, without the refreshes."""
        return [
            (path.removeprefix("/api/services/"), entity)
            for method, path, entity in self.calls
            if method == "POST" and path.startswith("/api/services/") and not path.endswith("update_entity")
        ]

    def listing(self) -> list[dict[str, Any]]:
        for entity_id, (reads, state) in list(self._pending.items()):
            if reads:
                self._pending[entity_id] = (reads - 1, state)
            else:
                self.states[entity_id] = state
                del self._pending[entity_id]
        found = [
            {
                "entity_id": entity_id,
                "state": state,
                "attributes": {"friendly_name": self.names[entity_id]},
                "last_reported": str(self.reports.get(entity_id, 0)),
            }
            for entity_id, state in self.states.items()
        ]
        # As Home Assistant does: the device's answer comes after the read that follows the asking.
        for entity_id in self._asked - self.dead:
            self.reports[entity_id] = self.reports.get(entity_id, 0) + 1
        self._asked.clear()
        return [*found, {"entity_id": "sensor.other", "state": "1", "attributes": {}}]

    def switch(self, entity_id: str, state: str) -> None:
        if entity_id in self.states and entity_id not in self.stuck:
            self._pending[entity_id] = (self.lag, state)


def _handler(fake: FakeHomeAssistant) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def _reply(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _serve(self) -> None:
            sent = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            entity = json.loads(sent).get("entity_id") if sent else None
            fake.calls.append((self.command, self.path, entity))
            for prefix, seconds in fake.delay.items():
                if self.path.startswith(prefix) or (entity and prefix == entity):
                    fake.closing.wait(seconds)
            if self.headers.get("Authorization") != f"Bearer {fake.token}":
                return self._reply(401, b"401: Unauthorized")
            for prefix, status in fake.fail.items():
                if self.path.startswith(prefix):
                    return self._reply(status, b"<html>error</html>")
            if self.command == "GET" and self.path == "/api/states":
                body = fake.body if fake.body is not None else json.dumps(fake.listing()).encode()
                return self._reply(200, body)
            if self.command == "POST" and self.path == "/api/template":
                return self._reply(200, json.dumps(sorted(fake.polled)).encode())
            if self.command == "POST" and self.path.endswith("/update_entity") and entity:
                fake.reports[entity] = fake.reports.get(entity, 0) + 1
                if entity in fake.polled:
                    fake._asked.add(entity)
                return self._reply(200, b"[]")
            if self.command == "POST" and self.path.startswith("/api/services/"):
                action = self.path.rsplit("/", 1)[1]
                if entity and action in ("turn_on", "turn_off"):
                    fake.switch(entity, action.removeprefix("turn_"))
                return self._reply(200, b"[]")
            return self._reply(404, b"404: Not Found")

        def do_GET(self) -> None:
            self._quietly()

        def do_POST(self) -> None:
            self._quietly()

        def _quietly(self) -> None:
            with contextlib.suppress(ConnectionError):  # the caller gave up, as it should after its timeout
                self._serve()

    return Handler


@contextmanager
def fake_home_assistant() -> Iterator[FakeHomeAssistant]:
    fake = FakeHomeAssistant()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(fake))
    server.daemon_threads = True
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        fake.closing.set()
        server.shutdown()
        server.server_close()
