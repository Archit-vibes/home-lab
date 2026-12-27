"""A fake Home Assistant on a loopback port: the REST calls Jarvis makes, with the failures a test asks for.

As the real one does (seen, 2026.12.3), `/api/states` sends a `last_reported` that moves only when the state changes,
because it keeps the JSON it made of a state. A template reads the live value.
"""

from __future__ import annotations

import contextlib
import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

HA_AUTH = "fake-ha-token"
ANSWER_S = 0.35  # how long after update_entity a WiZ device is asked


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
    reports: dict[str, int] = field(default_factory=dict)  # the live `last_reported`
    _cached: dict[str, tuple[str, int]] = field(default_factory=dict)  # state, `last_reported` when it was new
    _asked: dict[str, float] = field(default_factory=dict)  # entity id -> when its device's answer is in
    lag: int = 0  # reads of the old state before a change shows
    late_read: float = 0  # the first template read after the next refresh is served this much later
    stall: float = 0  # no template read is served for this long after the next refresh
    _late: float = 0
    _stalled_until: float = 0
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
        found = []
        for entity_id, state in self.states.items():
            if self._cached.get(entity_id, ("", 0))[0] != state:
                self._cached[entity_id] = (state, self.reports.get(entity_id, 0))
            attributes = {"friendly_name": self.names[entity_id]}
            last = str(self._cached[entity_id][1])
            found.append({"entity_id": entity_id, "state": state, "attributes": attributes, "last_reported": last})
        return [*found, {"entity_id": "sensor.other", "state": "1", "attributes": {}}]

    def render(self, template: str) -> list[str] | dict[str, str]:
        """The WiZ entities, or their live `last_reported` without the unavailable ones."""
        for entity_id, due in list(self._asked.items()):
            if due <= time.monotonic():
                del self._asked[entity_id]
                self.reports[entity_id] = self.reports.get(entity_id, 0) + 1
        if "last_reported" not in template:
            return sorted(self.polled)
        return {
            entity_id: str(self.reports.get(entity_id, 0))
            for entity_id in self.polled
            if self.states.get(entity_id, "unavailable") != "unavailable"
        }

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
            asked = json.loads(sent) if sent else {}
            entity = asked.get("entity_id")
            fake.calls.append((self.command, self.path, entity))
            for prefix, seconds in fake.delay.items():
                if self.path.startswith(prefix) or (entity and prefix == entity):
                    fake.closing.wait(seconds)
            if self.path == "/api/template":
                wait, fake._late = max(fake._late, fake._stalled_until - time.monotonic()), 0
                if wait > 0:
                    fake.closing.wait(wait)
            if self.headers.get("Authorization") != f"Bearer {fake.token}":
                return self._reply(401, b"401: Unauthorized")
            for prefix, status in fake.fail.items():
                if self.path.startswith(prefix):
                    return self._reply(status, b"<html>error</html>")
            if self.command == "GET" and self.path == "/api/states":
                body = fake.body if fake.body is not None else json.dumps(fake.listing()).encode()
                return self._reply(200, body)
            if self.command == "POST" and self.path == "/api/template":
                return self._reply(200, json.dumps(fake.render(asked["template"])).encode())
            if self.command == "POST" and self.path.endswith("/update_entity") and entity:
                fake.reports[entity] = fake.reports.get(entity, 0) + 1
                fake._late, fake.late_read = fake.late_read, 0
                if fake.stall:
                    fake._stalled_until, fake.stall = time.monotonic() + fake.stall, 0
                if entity in fake.polled and entity not in fake.dead:
                    fake._asked[entity] = time.monotonic() + ANSWER_S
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
