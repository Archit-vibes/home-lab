"""The app pointed at the fake Home Assistant."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from core.config import load_settings
from tests.fakes.app import running
from tests.fakes.homeassistant import HA_AUTH, FakeHomeAssistant

ROUTES = "/api/skills/smarthome"
DEVICES = {"desk light": "light.wiz_light", "fan plug": "switch.wiz_plug", "test fan": "fan.test_fan"}


@contextmanager
def jarvis(
    tmp_path: Path, url: str, token: str | None = HA_AUTH, timeout_s: float = 5, **changes: Any
) -> Iterator[TestClient]:
    base = load_settings({}).config
    config = base.model_copy(update={"skills": {**base.skills, "smarthome": {"url": url}}})
    config = config.model_copy(update={"outbound_timeout_s": timeout_s})
    env = {} if token is None else {"JARVIS_HA_TOKEN": token}
    with running(tmp_path, config=config, env=env, **changes) as client:
        yield client


def link(client: TestClient, name: str, entity_id: str) -> int:
    response = client.post(f"{ROUTES}/devices", json={"name": name, "entity_id": entity_id})
    assert response.status_code == 200, response.text
    return int(response.json()["item"]["id"])


@contextmanager
def linked(tmp_path: Path, home: FakeHomeAssistant, **kwargs: Any) -> Iterator[TestClient]:
    """The app with the three devices already named."""
    with jarvis(tmp_path, home.url, **kwargs) as client:
        for name, entity_id in DEVICES.items():
            link(client, name, entity_id)
        home.calls.clear()
        yield client
