"""A throwaway Home Assistant with the two simulated WiZ devices, for the `docker` test and for a trial by hand:
compose up, onboarding and a long-lived token by API (docs/research/wave-0.md section 4), devices added by IP.

Only this compose project's containers, network and volumes are made, and `down` removes them all.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
HA_PORT = 8123
UDP_PORTS = {"wiz-light": 38901, "wiz-plug": 38902}
SERVICES = ("homeassistant", *UDP_PORTS)
CLIENT_ID = f"http://127.0.0.1:{HA_PORT}/"


class Stack:
    def __init__(self, project: str, *, push: bool = True) -> None:
        self.url = f"http://127.0.0.1:{HA_PORT}"
        self.project = project
        self.env = {**os.environ, "WIZ_PUSH_FLAG": "--push" if push else "--no-push"}
        self.token = ""
        self.http = httpx.Client(base_url=self.url, timeout=30)

    def compose(self, *args: str, timeout: float = 300) -> str:
        files = ["-f", str(ROOT / "compose.yaml"), "-f", str(ROOT / "compose.test.yaml")]
        command = ["docker", "compose", "-p", self.project, *files, "--profile", "smarthome", *args]
        done = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=timeout, check=False)
        if done.returncode != 0:
            raise RuntimeError(f"docker compose {args[0]} failed: {done.stderr[-2000:]}")
        return done.stdout

    def up(self) -> None:
        self.compose("up", "-d", "--no-build", *SERVICES)

    def down(self) -> None:
        self.http.close()
        self.compose("down", "--volumes", "--remove-orphans")

    def container(self, service: str) -> str:
        return self.compose("ps", "-a", "-q", service).strip()

    def address(self, service: str) -> str:
        template = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
        command = ["docker", "inspect", "-f", template, self.container(service)]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        response = self.http.request(method, path, headers=headers, **kwargs)
        response.raise_for_status()
        return response.json()

    def wait_started(self, seconds: float = 240) -> None:
        """Until Home Assistant answers: onboarding first, then (with a token) its running state."""

        def ready() -> bool:
            if not self.token:
                return bool(self.http.get("/api/onboarding").status_code == 200)
            return bool(self.request("GET", "/api/config")["state"] == "RUNNING")

        wait(ready, seconds, "Home Assistant to start")

    def onboard(self) -> str:
        """Create a throwaway user and return a long-lived token for it."""
        self.wait_started()
        user = {"name": "Test", "username": "test", "password": secrets.token_urlsafe(16), "language": "en"}
        code = self.request("POST", "/api/onboarding/users", json=user | {"client_id": CLIENT_ID})["auth_code"]
        form = {"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID}
        self.token = self.request("POST", "/auth/token", data=form)["access_token"]
        # Finishing needs the sign-in token; a long-lived one is refused there (seen: 403).
        self.request("POST", "/api/onboarding/core_config")
        self.request("POST", "/api/onboarding/analytics")
        finish = {"client_id": CLIENT_ID, "redirect_uri": CLIENT_ID}
        self.request("POST", "/api/onboarding/integration", json=finish)
        with connect(f"ws://127.0.0.1:{HA_PORT}/api/websocket") as ws:
            ws.recv()  # auth_required
            ws.send(json.dumps({"type": "auth", "access_token": self.token}))
            if json.loads(ws.recv())["type"] != "auth_ok":
                raise RuntimeError("the websocket refused the token")
            ask = {"id": 1, "type": "auth/long_lived_access_token", "client_name": "jarvis", "lifespan": 365}
            ws.send(json.dumps(ask))
            self.token = json.loads(ws.recv())["result"]
        self.wait_started()
        return str(self.token)

    def add_wiz(self, service: str) -> dict[str, Any]:
        """Add one simulator by its IP address through Home Assistant's own WiZ integration."""
        flow = self.request("POST", "/api/config/config_entries/flow", json={"handler": "wiz"})["flow_id"]
        result = self.request("POST", f"/api/config/config_entries/flow/{flow}", json={"host": self.address(service)})
        if result["type"] != "create_entry":
            raise RuntimeError(f"Home Assistant did not add {service}: {result.get('errors') or result.get('reason')}")
        return dict(result)

    def wiz_entities(self) -> list[str]:
        response = self.http.post(
            "/api/template",
            headers={"Authorization": f"Bearer {self.token}"},
            json={"template": "{{ integration_entities('wiz') | to_json }}"},
        )
        response.raise_for_status()
        return [str(entity) for entity in json.loads(response.text)]

    def state(self, entity_id: str) -> str:
        return str(self.request("GET", f"/api/states/{entity_id}")["state"])

    def switch(self, entity_id: str, on: bool) -> None:
        service = f"/api/services/{entity_id.split('.')[0]}/turn_{'on' if on else 'off'}"
        self.request("POST", service, json={"entity_id": entity_id})

    def refresh(self, entity_id: str) -> None:
        self.request("POST", "/api/services/homeassistant/update_entity", json={"entity_id": entity_id})


def device(service: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Speak to a simulator directly, as something other than Home Assistant would."""
    message = json.dumps({"method": method, "params": params or {}}).encode()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(5)
        sock.sendto(message, ("127.0.0.1", UDP_PORTS[service]))
        reply = json.loads(sock.recv(4096))
    return dict(reply["result"])


def wait(check: Callable[[], bool], seconds: float, what: str, every: float = 0.25) -> float:
    """Seconds until `check` is true. A refused or broken connection counts as not yet."""
    start = time.monotonic()
    while True:
        try:
            if check():
                return time.monotonic() - start
        except (httpx.HTTPError, OSError):
            pass
        if time.monotonic() - start > seconds:
            raise TimeoutError(f"timed out after {seconds:g} s waiting for {what}")
        time.sleep(every)
