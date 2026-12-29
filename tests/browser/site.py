"""The running site and a person using it, for the browser tests."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from playwright.sync_api import Error, Locator, Page, expect

from core.auth import pin
from core.auth.sessions import COOKIE
from core.config import ROOT
from tests.fakes.app import PIN, add_skill, shipped_skills

START_SECONDS = 60
STOP_SECONDS = 20
# The page waits up to 10 s between tries (MAX_RETRY_MS in web/src/api/socket.ts), and then has to connect.
RECONNECT_MS = 25_000

LAB_MANIFEST = """
name: lab
actions:
  launch:
    phrases: ["launch the rocket"]
    confirm: true
  land:
    phrases: ["land the capsule"]
    confirm: true
  launches:
    phrases: ["count the launches"]
  wait:
    phrases: ["wait for the signal"]
  crash:
    phrases: ["crash the lab"]
  refuse:
    phrases: ["refuse the order"]
"""
LAB_HANDLER = """
import asyncio

from core.skills.api import Confirmation, SkillError

done = []


async def confirm_launch(ctx):
    return Confirmation("Launch the rocket?", {})


async def launch(ctx):
    done.append(1)
    return "Launched."


async def land(ctx):
    return "Landed."


async def launches(ctx):
    return f"Launches so far: {len(done)}"


async def wait(ctx):
    while not (ctx.settings.data_dir / "signal").exists():
        await asyncio.sleep(0.02)
    return "Signal seen."


async def crash(ctx):
    raise RuntimeError("private detail of the crash")


async def refuse(ctx):
    raise SkillError("The lab is closed today.")
"""
UNSET_MANIFEST = """
name: attic
requires: {env: [JARVIS_ATTIC_KEY]}
actions:
  look:
    phrases: ["look in the attic"]
"""
UNSET_HANDLER = """
async def look(ctx):
    return "Dusty."
"""


class Site:
    """The app in its own process, with its own data folder and the test skills beside the shipped ones."""

    def __init__(self, folder: Path, web: Path) -> None:
        self.folder = folder
        self.data = folder / "data"
        self.log = folder / "server.log"
        self.now: str | None = None
        self.port = 0
        self.token: str | None = None  # of the one sign-in that all windows share, as tabs of one browser do
        self._web = web
        self._process: subprocess.Popen[str] | None = None
        self._skills = shipped_skills(folder)
        add_skill(self._skills, "lab", LAB_MANIFEST, LAB_HANDLER)
        add_skill(self._skills, "attic", UNSET_MANIFEST, UNSET_HANDLER)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> None:
        """Start, or start again on the same port."""
        if not (self.data / "jarvis.db").exists():  # once: setting it again would end the sessions
            with suppress(OSError, sqlite3.Error):  # a test may have made the folder unusable
                pin.store(self.data, PIN, 6)
        options = {
            "port": self.port,
            "data": str(self.data),
            "skills": str(self._skills),
            "web": str(self._web),
            "now": self.now,
        }
        with self.log.open("a", encoding="utf-8") as log:
            process = self._process = subprocess.Popen(
                [sys.executable, "-m", "tests.browser.serve", json.dumps(options)],
                cwd=ROOT,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
                text=True,
            )
        assert process.stdout
        too_slow = threading.Timer(START_SECONDS, process.kill)
        too_slow.start()
        try:
            line = process.stdout.readline()
        finally:
            too_slow.cancel()
        ready = re.fullmatch(r"ready (\d+)\n", line)
        assert ready, f"the server did not start: {self.log.read_text(encoding='utf-8')[-2000:]}"
        self.port = int(ready[1])

    def stop(self) -> None:
        """As Ctrl+C or `docker stop` does: connections are closed and running commands may finish."""
        self._end(kill=False)

    def kill(self) -> None:
        """As a crash or a power cut."""
        self._end(kill=True)

    def _end(self, *, kill: bool) -> None:
        process, self._process = self._process, None
        if not process:
            return
        assert process.stdin and process.stdout
        if kill:
            process.kill()
        with suppress(OSError):
            process.stdin.close()
        try:
            process.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            if sys.platform == "win32":  # the launcher's child holds the pipe, and closing it would wait forever
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
            process.kill()
            process.wait()
            raise AssertionError(f"the server did not stop within {STOP_SECONDS} s") from None
        finally:
            process.stdout.close()


class Person:
    """What a person does and sees. On the phone they tap, on the laptop they click and press Enter."""

    def __init__(self, page: Page, site: Site, *, phone: bool) -> None:
        self.page = page
        self.site = site
        self.phone = phone
        self.box = page.get_by_role("textbox", name="Command")
        self.send = page.get_by_role("button", name="Send")
        self.status = page.get_by_role("status")
        self.replies = page.get_by_role("list", name="Replies").get_by_role("listitem")
        self.question = page.get_by_role("group", name="Confirm")
        self.notes = page.get_by_role("region", name="Notes").get_by_role("listitem")

    def open(self, path: str = "", *, signed_in: bool = True) -> None:
        """Signed in with the PIN first, unless `signed_in` is False."""
        if signed_in:
            self.sign_in()
        self.page.goto(self.site.url + path)

    def sign_in(self) -> None:
        """`POST /api/auth/pin` from the first window; a later one gets the same cookie."""
        url = self.site.url
        context = self.page.context
        if self.site.token:
            context.add_cookies([{"name": COOKIE, "value": self.site.token, "url": url}])
        try:
            if self.page.request.get(url + "api/auth/status").json().get("unlocked"):
                return
            origin = {"Origin": url.rstrip("/")}
            if self.page.request.post(url + "api/auth/pin", data={"pin": PIN}, headers=origin).ok:
                self.site.token = next(c["value"] for c in context.cookies() if c.get("name") == COOKIE)
        except Error:
            pass  # the site is not running: the test is about that

    def press(self, target: Locator) -> None:
        if self.phone:
            target.tap()
        else:
            target.click()

    def button(self, name: str) -> Locator:
        return self.question.get_by_role("button", name=name, exact=True)

    def go(self, screen: str) -> None:
        self.press(self.page.get_by_role("navigation").get_by_role("link", name=screen, exact=True))

    def connected(self, timeout: float | None = None) -> None:
        expect(self.send).to_be_enabled(timeout=timeout)
        expect(self.status).to_have_text("")

    def submit(self, text: str) -> None:
        """Type and send, without waiting for the reply."""
        expect(self.send).to_be_enabled()
        self.box.fill(text)
        if self.phone:
            self.send.tap()
        else:
            self.box.press("Enter")

    def reply(self, number: int = -1) -> Locator:
        """The answer in one entry of the reply area, the newest by default."""
        return self.replies.nth(number).locator("p").last

    def say(self, text: str) -> str:
        """Send a command, wait for its reply and return the text as the page holds it."""
        before = self.replies.count()
        self.submit(text)
        expect(self.replies).to_have_count(before + 1)
        expect(self.reply()).not_to_have_text("...")
        return self.reply().evaluate("element => element.textContent")  # type: ignore[no-any-return]

    def get(self, path: str) -> Any:
        """What the site's own API answers."""
        response = self.page.request.get(self.site.url + path)
        assert response.ok, response.status
        return response.json()

    def saved_notes(self) -> list[str]:
        """Every stored note, oldest first."""
        return [item["text"] for item in reversed(self.get("api/skills/notes/items")["items"])]


OpenPerson = Callable[[], Person]
