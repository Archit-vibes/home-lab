"""Start, stop and kill a real server process, and talk to it over HTTP and WebSocket."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import sqlite3
import struct
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import ExitStack, closing, suppress
from functools import partial
from pathlib import Path
from typing import Any

import httpx
import yaml
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import ClientConnection, connect

from core.auth import pin
from core.auth.sessions import COOKIE
from core.config import ROOT
from core.db.migrate import MigrationError
from tests.integration.serve import image_command

LAB = Path(__file__).resolve().parent / "lab"
# On Windows the venv's python.exe only starts the real one and passes on its exit. Starting that directly, as
# `multiprocessing` does, means the process killed and waited for is the one holding the database.
PYTHON: str = getattr(sys, "_base_executable", sys.executable) if os.name == "nt" else sys.executable
WAIT = 30.0  # only how long a failing test takes; nothing waits this long when it passes
PIN = "246810"


def wait_until(condition: Callable[[], object], what: str) -> None:
    deadline = time.monotonic() + WAIT
    while not condition():
        assert time.monotonic() < deadline, f"gave up waiting until {what}"
        time.sleep(0.01)


def reset(connection: socket.socket) -> None:
    """Close with a TCP reset, as a lost network looks to the server."""
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))
    with suppress(OSError):
        connection.shutdown(socket.SHUT_RD)  # wakes a thread reading from it
    connection.close()


ON_SCREEN = "the question on screen"


class Socket:
    """A browser's WebSocket, in short."""

    def __init__(self, connection: ClientConnection) -> None:
        self.connection = connection
        self.shown: str | None = None  # the question the page has Yes and No up for

    def send(self, type: str, **fields: Any) -> None:
        self.connection.send(json.dumps({"type": type, **fields}))

    def receive(self, timeout: float = WAIT) -> dict[str, Any]:
        message = self.connection.recv(timeout=timeout)
        assert isinstance(message, str)
        body: dict[str, Any] = json.loads(message)
        if body.get("type") == "result" and body.get("confirm"):
            self.shown = body["confirm"]["id"]
        return body

    def say(self, id: str, text: str, shown: str | None = ON_SCREEN) -> None:
        """Send a typed command as the page does: with the id of the question on screen, which it then takes down
        (D-069). Pass `shown` to send another id, or None for none."""
        confirm_id = self.shown if shown == ON_SCREEN else shown
        self.shown = None
        self.send("text", id=id, text=text, **({} if confirm_id is None else {"confirm_id": confirm_id}))

    def ask(self, id: str, text: str, shown: str | None = ON_SCREEN) -> dict[str, Any]:
        """Send a typed command and wait for its own answer."""
        self.say(id, text, shown)
        answer = self.receive()
        assert (answer["type"], answer["id"]) == ("result", id), answer
        return answer

    def alive(self) -> bool:
        self.send("ping")
        return self.receive() == {"type": "pong"}

    def close_code(self) -> int:
        try:
            message = self.connection.recv(timeout=WAIT)
        except ConnectionClosed as closed:
            assert closed.rcvd is not None, "the connection was cut without a close code"
            return closed.rcvd.code
        raise AssertionError(f"not closed: {message!r}")

    def cut(self) -> None:
        """Lose the connection the hard way: no closing handshake, a TCP reset."""
        reset(self.connection.socket)


class Server:
    """One data folder and the process serving it. The process may be stopped or killed and started again."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.data_dir = folder / "data"
        self.skills_dir = folder / "skills"
        self.personalities_dir = folder / "personalities"
        self.gates = folder / "gates"
        self.log_file = folder / "server.log"
        self.routes_file = folder / "routes.json"
        self.config: dict[str, Any] = {"skills": {"lab": {"gates": str(self.gates)}}}
        self.port = 0
        self._process: subprocess.Popen[bytes] | None = None
        self._http: httpx.Client | None = None
        self._sockets = ExitStack()
        folder.mkdir(exist_ok=True)
        self.gates.mkdir()
        ignored = shutil.ignore_patterns("tests", "__pycache__")
        shutil.copytree(ROOT / "skills", self.skills_dir, ignore=ignored)
        shutil.copytree(LAB, self.skills_dir / "lab", ignore=ignored)
        shutil.copytree(ROOT / "personalities", self.personalities_dir)

    # The process

    def start(self) -> Server:
        self._set_pin()
        self._launch([PYTHON, "-m", "tests.integration.serve"])
        assert self._process is not None and self._process.stdout is not None
        line = self._process.stdout.readline().strip()  # empty when the process ended instead
        assert line, f"the server did not start:\n{self.log()}"
        self._listen_on(int(line))
        self.sign_in()
        return self

    def start_entry_point(self) -> Server:
        """The command of the Dockerfile: shipped skills and personalities, and a port chosen beforehand."""
        self._set_pin()
        for _ in range(5):  # another program may take the free port first
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            version = secrets.token_hex(8)  # tells this server from any other on the port
            self._launch(
                [PYTHON, "-m", *image_command(), "--host", "127.0.0.1", "--port", str(port)],  # the last ones count
                JARVIS_SITE_ORIGIN=f"http://127.0.0.1:{port}",
                JARVIS_VERSION=version,
            )
            self._listen_on(port)
            wait_until(partial(self._ended_or_answers, version), "the server answered or ended")
            if not self._ended():
                self.sign_in()
                return self
            self._forget()
        raise AssertionError(f"the server did not start:\n{self.log()}")

    # Unlocking, as a person does: a PIN set the way `set_pin` sets it, then `POST /api/auth/pin`

    def _set_pin(self) -> None:
        """Once per data folder: setting it again would end the sessions a restart is meant to keep."""
        with suppress(sqlite3.Error, MigrationError, OSError):  # a test may have made the database unusable
            database = self.data_dir / "jarvis.db"
            if database.exists():
                with closing(sqlite3.connect(database, timeout=WAIT)) as connection:
                    if connection.execute("SELECT 1 FROM settings WHERE key = ?", (pin.PIN_KEY,)).fetchone():
                        return
            pin.store(self.data_dir, PIN, 6)

    def sign_in(self) -> None:
        """A server that cannot unlock (not ready, say) is left signed out, for the test to see."""
        with suppress(httpx.TransportError):
            self.http.post("/api/auth/pin", json={"pin": PIN})

    def anonymous(self) -> httpx.Client:
        """A client with no session, for what must be refused. The caller closes it."""
        return httpx.Client(base_url=self.origin, headers={"Origin": self.origin}, timeout=WAIT, trust_env=False)

    def _ended(self) -> bool:
        return self._process is None or self._process.poll() is not None

    def _ended_or_answers(self, version: str) -> bool:
        if self._ended():
            return True
        try:
            health = self.http.get("/api/health", timeout=5)
        except httpx.TransportError:
            return False
        return bool(health.json() == {"status": "ok", "version": version})

    def _listen_on(self, port: int) -> None:
        self.port = port
        self._http = httpx.Client(base_url=self.origin, headers={"Origin": self.origin}, timeout=WAIT, trust_env=False)

    def _launch(self, command: list[str], **extra: str) -> None:
        assert self._process is None, "already running"
        config_file = self.folder / "jarvis.yaml"
        config_file.write_text(yaml.safe_dump(self.config), encoding="utf-8")
        env = {name: value for name, value in os.environ.items() if not name.startswith("JARVIS_")}
        env |= {
            "JARVIS_DATA_DIR": str(self.data_dir),
            "JARVIS_CONFIG": str(config_file),
            "TEST_SKILLS_DIR": str(self.skills_dir),
            "TEST_PERSONALITIES_DIR": str(self.personalities_dir),
            "TEST_WEB_DIR": str(self.folder / "no-web"),
            "TEST_ROUTES_FILE": str(self.routes_file),
            "PYTHONDONTWRITEBYTECODE": "1",
            "__PYVENV_LAUNCHER__": sys.executable,
            **extra,
        }
        with self.log_file.open("ab") as log:
            self._process = subprocess.Popen(
                command, cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log
            )

    def stop(self) -> int:
        """Shut down the orderly way and give the exit code."""
        self.begin_stop()
        return self.finish_stop()

    def begin_stop(self) -> None:
        assert self._process is not None and self._process.stdin is not None
        self._process.stdin.close()

    def finish_stop(self) -> int:
        assert self._process is not None
        code = self._process.wait(WAIT)
        self._forget()
        return code

    def kill(self) -> None:
        """End the process at once, as a power cut or `docker kill` would."""
        assert self._process is not None
        self._process.kill()
        self._process.wait(WAIT)
        self._forget()

    def restart(self) -> None:
        self.kill()
        self.start()

    def close(self) -> None:
        """For the fixture: leave nothing running, whatever happened."""
        if self._process is not None:
            self.kill()

    def _forget(self) -> None:
        assert self._process is not None and self._process.stdout is not None and self._process.stdin is not None
        self._process.stdin.close()
        self._process.stdout.close()
        self._process = None
        self._sockets.close()
        if self._http:
            self._http.close()

    # Talking to it

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def http(self) -> httpx.Client:
        assert self._http is not None
        return self._http

    def socket(self, *, origin: str | None = "", headers: dict[str, str] | None = None, session: bool = True) -> Socket:
        """Closed with the server at the latest. `origin=None` sends none; `session=False` sends no cookie."""
        token = self.http.cookies.get(COOKIE) if session else None
        if token:
            headers = {"Cookie": f"{COOKIE}={token}", **(headers or {})}
        connecting = connect(
            f"ws://127.0.0.1:{self.port}/api/ws",
            origin=self.origin if origin == "" else origin,  # type: ignore[arg-type]
            additional_headers=headers,
            open_timeout=WAIT,
            close_timeout=WAIT,
            proxy=None,
            max_size=None,
        )
        return Socket(self._sockets.enter_context(connecting))

    def say(self, text: str) -> dict[str, Any]:
        response = self.http.post("/api/command", json={"text": text})
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    def confirm(self, id: str, answer: str = "yes") -> httpx.Response:
        return self.http.post("/api/confirm", json={"id": id, "answer": answer})

    # Slow handlers: the lab skill waits at a gate until the test opens it

    def reached(self, name: str) -> None:
        wait_until((self.gates / f"{name}.reached").exists, f"the handler reached the gate {name}")

    def open(self, name: str) -> None:
        (self.gates / f"{name}.open").touch()

    # What is on disk

    def rows(self, sql: str) -> list[tuple[Any, ...]]:
        with closing(sqlite3.connect(self.data_dir / "jarvis.db", timeout=WAIT)) as database:
            return database.execute(sql).fetchall()

    def notes(self) -> list[str]:
        return [text for (text,) in self.rows("SELECT text FROM notes ORDER BY id")]

    def runs(self, name: str) -> list[str]:
        """The stages the lab skill recorded for `name`, oldest first."""
        return [stage for (found, stage) in self.rows("SELECT name, stage FROM lab_runs ORDER BY id") if found == name]

    def history(self) -> list[tuple[Any, ...]]:
        """(heard_text, action, result, status, source), oldest first."""
        return self.rows("SELECT heard_text, action, result, status, source FROM history ORDER BY id")

    # Sharing one process between tests

    def tables(self) -> dict[str, list[tuple[Any, ...]]]:
        """Every table and its rows."""
        names = self.rows("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
        return {name: self.rows(f'SELECT * FROM "{name}"') for (name,) in names}

    def put_back(self, tables: dict[str, list[tuple[Any, ...]]]) -> None:
        """Back to how it was at the start, for the next test. Fails when this test did not leave the server well.

        No command may be running still: tests that lose a connection without waiting for its commands need a server
        of their own.
        """
        reached, opened = ({gate.stem for gate in self.gates.glob(f"*.{kind}")} for kind in ("reached", "open"))
        assert reached <= opened, f"handlers left waiting at a gate: {reached - opened}"
        self._sockets.close()
        assert self.http.get("/api/health").status_code == 200
        assert self.say("what time is it")["status"] == "ok"  # also cancels an open question
        # The session is extended after the reply has gone; a request that follows is served after that write.
        assert self.http.get("/api/personalities").status_code == 200
        with closing(sqlite3.connect(self.data_dir / "jarvis.db", timeout=WAIT)) as database, database:
            database.execute("BEGIN IMMEDIATE")
            for name, rows in tables.items():
                database.execute(f'DELETE FROM "{name}"')
                if rows:
                    database.executemany(f'INSERT INTO "{name}" VALUES ({", ".join("?" * len(rows[0]))})', rows)
        assert self.tables() == tables
        for gate in self.gates.iterdir():
            gate.unlink()

    def assert_intact(self) -> None:
        assert self.rows("PRAGMA integrity_check") == [("ok",)]
        assert self.rows("PRAGMA foreign_key_check") == []

    def log(self) -> str:
        return self.log_file.read_text(encoding="utf-8", errors="replace") if self.log_file.exists() else ""
