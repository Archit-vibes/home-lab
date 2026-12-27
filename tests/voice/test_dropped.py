"""D-064 (TF-08) with really dropped connections: a question ends with the connection it was asked on."""

import asyncio
import json
import socket
import struct
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from websockets.sync.client import ClientConnection, connect
from websockets.typing import Origin

from core.app import create_app
from core.pipeline import NOT_HERE, NOTHING_TO_CONFIRM
from tests.fakes.app import FakeClock, add_skill, settings_for, shipped_skills, sign_in_to_server
from tests.fakes.server import WAIT, Served, serve

ORIGIN = "http://127.0.0.1:8000"
MANIFEST = """
name: gate
actions:
  fire:
    phrases: ["fire the rocket"]
    confirm: true
"""
# The events are `threading.Event`s, so that the test can hold the handler and let it go.
HANDLER = """
import asyncio
import threading

from core.skills.api import Confirmation

asking, may_ask, running, may_run = (threading.Event() for _ in range(4))
may_ask.set()
may_run.set()
fired = []


async def confirm_fire(ctx):
    asking.set()
    await asyncio.to_thread(may_ask.wait, 15)
    return Confirmation("Fire?", {})


async def fire(ctx):
    running.set()
    await asyncio.to_thread(may_run.wait, 15)
    fired.append(True)
    return "Fired."
"""


@dataclass
class Page:
    connection: ClientConnection

    def send(self, **message: Any) -> None:
        self.connection.send(json.dumps(message))

    def receive(self) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.connection.recv(timeout=WAIT))
        return body

    def say(self, text: str, id: str = "c") -> dict[str, Any]:
        self.send(type="text", id=id, text=text)
        return self.receive()

    def cut(self) -> None:
        """Gone the hard way: a TCP reset, no closing handshake."""
        linger = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)  # the C struct differs
        self.connection.socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
        self.connection.socket.close()


@dataclass
class Site:
    served: Served
    cookie: str
    http: httpx.Client
    sockets: ExitStack

    def page(self) -> Page:
        url = f"ws://127.0.0.1:{self.served.port}/api/ws"
        made = connect(url, origin=Origin(ORIGIN), additional_headers={"Cookie": self.cookie}, proxy=None)
        return Page(self.sockets.enter_context(made))

    def post(self, path: str, **body: str) -> httpx.Response:
        return self.http.post(path, json=body)

    def skill(self) -> Any:
        return sys.modules["jarvis_skills.gate.handler"]

    def until(self, done: Callable[[], object], what: str) -> None:
        deadline = time.monotonic() + WAIT
        while not done():
            assert time.monotonic() < deadline, what
            time.sleep(0.02)

    def questions(self) -> int:
        return len(self.served.app.state.pipeline._pending)

    def history(self) -> list[str]:
        read = self.served.app.state.db.fetch_all("SELECT status FROM history ORDER BY id")
        return [row["status"] for row in asyncio.run_coroutine_threadsafe(read, self.served.loop).result(WAIT)]


@pytest.fixture
def site(tmp_path: Path) -> Iterator[Site]:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "gate", MANIFEST, HANDLER)
    app = create_app(settings_for(tmp_path, skills_dir=skills), clock=FakeClock())
    with serve(app) as served:
        url = f"http://127.0.0.1:{served.port}"
        cookie = sign_in_to_server(tmp_path / "data", url, ORIGIN)
        headers = {"Cookie": cookie, "Origin": ORIGIN}
        with httpx.Client(base_url=url, headers=headers, timeout=WAIT, trust_env=False) as http, ExitStack() as sockets:
            yield Site(served, cookie, http, sockets)


def test_a_question_dies_with_its_connection(site: Site) -> None:
    page = site.page()
    question = page.say("fire the rocket")["confirm"]["id"]
    page.cut()
    site.until(lambda: not site.questions(), "the question was still held")
    again = site.page()
    again.send(type="confirm", id="c1", confirm_id=question, answer="yes")
    assert again.receive()["message"] == "That question has expired."
    assert again.say("yes")["reply"] == NOTHING_TO_CONFIRM
    assert site.post("/api/confirm", id=question, answer="yes").status_code == 404
    assert site.skill().fired == []


def test_a_drop_while_the_question_is_being_made_asks_nothing(site: Site) -> None:
    skill_loaded = site.page()
    skill = site.skill()
    skill.may_ask.clear()
    skill_loaded.send(type="text", id="c1", text="fire the rocket")
    assert skill.asking.wait(WAIT)
    skill_loaded.cut()
    time.sleep(0.3)  # the server reads the reset while the question is still unmade
    skill.may_ask.set()
    site.until(lambda: site.history() == ["cancelled"], "the question was not cancelled")
    assert not site.questions()
    assert site.page().say("yes")["reply"] == NOTHING_TO_CONFIRM
    assert skill.fired == []


def test_an_accepted_yes_runs_once_although_its_connection_drops(site: Site) -> None:
    page = site.page()
    question = page.say("fire the rocket")["confirm"]["id"]
    skill = site.skill()
    skill.may_run.clear()
    page.send(type="confirm", id="c2", confirm_id=question, answer="yes")
    assert skill.running.wait(WAIT)
    page.cut()
    time.sleep(0.3)
    skill.may_run.set()
    site.until(lambda: "ok" in site.history(), "the confirmed action was lost")
    assert skill.fired == [True] and site.history() == ["confirm", "ok"]


def test_a_bare_yes_on_another_connection_runs_nothing(site: Site) -> None:
    asker, other = site.page(), site.page()
    question = asker.say("fire the rocket")["confirm"]["id"]
    assert other.say("yes")["reply"] == NOT_HERE
    assert asker.say("yes")["reply"] == NOTHING_TO_CONFIRM  # not left waiting for a later, mistaken yes
    assert site.post("/api/confirm", id=question, answer="yes").status_code == 404
    assert site.skill().fired == []


@pytest.mark.parametrize("asked_over", ["socket", "http"])
@pytest.mark.parametrize("word", ["yes", "no", "Jarvis, yes"])
def test_a_bare_answer_over_plain_http_never_answers(site: Site, asked_over: str, word: str) -> None:
    page = site.page()
    if asked_over == "socket":
        page.say("fire the rocket")
    else:
        assert site.post("/api/command", text="fire the rocket").json()["status"] == "confirm"
    answer = site.post("/api/command", text=word).json()
    assert (answer["status"], answer["reply"]) == ("unknown", NOT_HERE)
    assert site.skill().fired == []


def test_a_question_asked_over_http_is_answered_by_its_id(site: Site) -> None:
    question = site.post("/api/command", text="fire the rocket").json()["confirm"]["id"]
    assert site.post("/api/confirm", id=question, answer="yes").json()["reply"] == "Fired."
    assert site.skill().fired == [True]
