"""The whole deployment in containers: the real image, a real Home Assistant with simulated WiZ devices and a test fan,
and the mock Google. Only this compose project's containers, network, volumes and image are made, and removed again.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

import httpx
import pytest
from websockets.sync.client import connect
from websockets.typing import Origin

from core.auth.sessions import COOKIE
from core.config import ROOT
from tests.integration.harness import PIN, WAIT, Socket
from tests.smarthome import ha_stack

PORT, HA_PORT, GOOGLE_PORT = 8151, 8152, 8153
UDP_PORTS = {"wiz-light": 8154, "wiz-plug": 8155}
PORTS_FILE = Path(__file__).with_name("compose.ports.yaml")
SMART = "/api/skills/smarthome"
SIGN_IN_AGAIN = (
    "Sign in to Google again: run docker compose run --rm -p 127.0.0.1:8765:8765 jarvis"
    " python -m integrations.google.signin"
)
# WiZ makes no fan that Home Assistant switches, so this one is a test entity (D-028).
FAN = """
input_boolean:
  test_fan:
template:
  - fan:
      - name: Test fan
        unique_id: jarvis_test_fan
        state: "{{ states('input_boolean.test_fan') }}"
        turn_on: {action: input_boolean.turn_on, target: {entity_id: input_boolean.test_fan}}
        turn_off: {action: input_boolean.turn_off, target: {entity_id: input_boolean.test_fan}}
"""


class Deployment(ha_stack.Stack):
    """`compose.yaml` and `compose.test.yaml`, with ports of its own."""

    def __init__(self, project: str) -> None:
        super().__init__(project, push=False)  # as for a real device behind a bridge network
        self.origin = f"http://127.0.0.1:{PORT}"
        self.site = httpx.Client(base_url=self.origin, headers={"Origin": self.origin}, timeout=60, trust_env=False)
        self.mock = httpx.Client(base_url=f"http://127.0.0.1:{GOOGLE_PORT}", timeout=10, trust_env=False)

    def compose(self, *args: str, timeout: float = 900, stdin: str | None = None) -> str:
        files = [str(ROOT / "compose.yaml"), str(ROOT / "compose.test.yaml"), str(PORTS_FILE)]
        command = ["docker", "compose", "-p", self.project, *(part for file in files for part in ("-f", file))]
        done = subprocess.run(
            [*command, "--profile", "smarthome", *args],
            env=self.env,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
        if done.returncode != 0:
            raise RuntimeError(f"docker compose {args[0]} failed: {done.stderr[-2000:]}")
        return done.stdout

    def up(self) -> None:
        self.compose("build", "jarvis")
        super().up()
        self.onboard()
        for service in UDP_PORTS:
            self.add_wiz(service)
        self.compose("exec", "-T", "homeassistant", "sh", "-c", "cat >> /config/configuration.yaml", stdin=FAN)
        self.compose("restart", "homeassistant")
        self.wait_started()
        ha_stack.wait(lambda: self.state("fan.test_fan") == "off", 60, "the test fan")
        self.start_jarvis(self.token)
        self.compose("exec", "-T", "jarvis", "python", "-m", "core.auth.set_pin", stdin=f"{PIN}\n{PIN}\n")
        self.unlock()

    def down(self) -> None:
        self.site.close()
        self.mock.close()
        self.http.close()
        self.compose("down", "--volumes", "--remove-orphans", "--rmi", "local")

    # Jarvis

    def start_jarvis(self, ha_token: str) -> None:
        """Also with another token: the container is made anew, the data volume stays."""
        self.env["JARVIS_TEST_HA_TOKEN"] = ha_token
        self.compose("up", "-d", "--no-build", "--wait", "jarvis")

    def unlock(self) -> None:
        self.site.cookies.clear()
        self.site.post("/api/auth/pin", json={"pin": PIN}).raise_for_status()

    def healthy(self) -> bool:
        return self.site.get("/api/health").status_code == 200

    def say(self, text: str) -> dict[str, Any]:
        response = self.site.post("/api/command", json={"text": text})
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    def told(self, text: str) -> tuple[str, str]:
        result = self.say(text)
        return result["status"], result["reply"]

    def timed(self, text: str) -> tuple[str, str, float]:
        start = time.monotonic()
        return *self.told(text), time.monotonic() - start

    @contextmanager
    def page(self) -> Iterator[Socket]:
        headers = {"Cookie": f"{COOKIE}={self.site.cookies[COOKIE]}"}
        address = f"ws://127.0.0.1:{PORT}/api/ws"
        with connect(
            address, origin=Origin(self.origin), additional_headers=headers, open_timeout=WAIT, proxy=None
        ) as found:
            yield Socket(found)

    def yes_to(self, asked: dict[str, Any]) -> tuple[str, str]:
        assert asked["status"] == "confirm", asked
        result = self.site.post("/api/confirm", json={"id": asked["confirm"]["id"], "answer": "yes"}).json()
        return result["status"], result["reply"]

    def python(self, script: str, *args: str) -> str:
        """In the running Jarvis container, as its own user."""
        return self.compose("exec", "-T", "jarvis", "python", "-c", script, *args).strip()

    def rows(self, sql: str) -> list[list[Any]]:
        script = (
            "import json, sqlite3, sys;"
            "print(json.dumps(sqlite3.connect('/data/jarvis.db').execute(sys.argv[1]).fetchall()))"
        )
        found: list[list[Any]] = json.loads(self.python(script, sql))
        return found

    # Its devices

    def link(self, name: str, entity_id: str) -> None:
        self.site.post(f"{SMART}/devices", json={"name": name, "entity_id": entity_id}).raise_for_status()

    def states(self) -> dict[str, str]:
        response = self.site.get(f"{SMART}/devices")
        response.raise_for_status()
        return {item["name"]: item["state"] for item in response.json()["items"]}

    # The mock Google

    def google(self, **change: Any) -> dict[str, Any]:
        """Change it, and get the requests seen and the events held."""
        response = self.mock.post("/_mock", json=change)
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    def google_fault(self, match: str, kind: str, times: int | None = None, seconds: float = 30) -> None:
        self.google(fault={"match": match, "kind": kind, "times": times, "seconds": seconds})

    def titles(self) -> list[str]:
        return [event.get("summary", "") for event in self.google()["events"]]

    def google_sign_in(self) -> None:
        self.compose("run", "--rm", "--no-deps", "-T", "jarvis", "python", "-m", "tests.fakes.google_signin")

    def docker(self, *args: str) -> str:
        return subprocess.run(["docker", *args], capture_output=True, text=True, check=True, timeout=120).stdout

    def inspect(self, service: str) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(self.docker("inspect", self.container(service)))[0]
        return found


@contextmanager
def deployment(project: str) -> Iterator[Deployment]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ha_stack, "HA_PORT", HA_PORT)
        patch.setattr(ha_stack, "CLIENT_ID", f"http://127.0.0.1:{HA_PORT}/")
        patch.setattr(ha_stack, "UDP_PORTS", UDP_PORTS)
        found = Deployment(project)
        try:
            found.up()
            yield found
        finally:
            with suppress(httpx.HTTPError):
                found.google(reset=True)
            found.down()
