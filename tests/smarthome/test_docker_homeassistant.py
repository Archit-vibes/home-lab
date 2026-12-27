"""The real Home Assistant image with the simulated WiZ light and plug, end to end through Jarvis (R-119, R-205).

Simulated WiZ: no real device. Run alone: `python scripts/machine_lock.py --name x -- pytest -m docker -n 0
tests/smarthome`. It takes 127.0.0.1:8123 and removes its containers, network and volume when it ends.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from core.config import ROOT
from tests.fakes.app import say
from tests.smarthome.ha_stack import Stack, device, wait
from tests.smarthome.support import ROUTES, jarvis, link

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def stack() -> Iterator[Stack]:
    """Push off, as for a real device behind a bridge network."""
    found = Stack(f"jarvis-ha-test-{os.getpid()}", push=False)
    try:
        found.up()
        found.onboard()
        for service in ("wiz-light", "wiz-plug"):
            found.add_wiz(service)
        yield found
    finally:
        found.down()


@pytest.fixture(scope="module")
def client(stack: Stack, tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    tmp_path: Path = tmp_path_factory.mktemp("jarvis")
    with jarvis(tmp_path, stack.url, token=stack.token, timeout_s=10) as found:
        wait(lambda: len(_entities(found)) >= 2, 30, "the WiZ entities")
        offered = _entities(found)
        link(found, "desk light", next(e for e in offered if e.startswith("light.")))
        link(found, "fan plug", next(e for e in offered if e.startswith("switch.")))
        yield found


def _entities(client: TestClient) -> list[str]:
    return [item["entity_id"] for item in client.get(f"{ROUTES}/entities").json()["items"]]


def _states(client: TestClient) -> dict[str, Any]:
    return {item["name"]: item["state"] for item in client.get(f"{ROUTES}/devices").json()["items"]}


DEVICES = [("desk light", "wiz-light"), ("fan plug", "wiz-plug")]


def test_both_are_wiz_entities_added_by_ip(stack: Stack, client: TestClient) -> None:
    linked = {item["entity_id"] for item in client.get(f"{ROUTES}/devices").json()["items"]}
    assert linked <= set(stack.wiz_entities())


@pytest.mark.parametrize(("name", "service"), DEVICES)
def test_on_and_off_as_read_from_the_simulator(client: TestClient, name: str, service: str) -> None:
    for state in ("on", "off"):
        result = say(client, f"turn {name} {state}")
        assert (result["status"], result["reply"]) == ("ok", f"{name.capitalize()} is {state}.")
        assert device(service, "getPilot")["state"] is (state == "on")


@pytest.mark.parametrize(("name", "service"), DEVICES)
def test_status_after_a_change_outside(client: TestClient, name: str, service: str) -> None:
    for state in (True, False):
        device(service, "setPilot", {"state": state})
        assert say(client, f"is {name} on")["reply"] == f"{name.capitalize()} is {'on' if state else 'off'}."


@pytest.mark.parametrize(("name", "service"), DEVICES)
def test_an_unchanged_device_keeps_answering(client: TestClient, name: str, service: str) -> None:
    assert say(client, f"turn {name} on")["status"] == "ok"
    for _ in range(2):
        assert say(client, f"is {name} on")["reply"] == f"{name.capitalize()} is on."
        assert _states(client)[name] == "on"
    assert say(client, f"turn {name} off")["status"] == "ok"
    assert device(service, "getPilot")["state"] is False


def test_the_dashboard_follows_within_ten_seconds(client: TestClient) -> None:
    device("wiz-light", "setPilot", {"state": True})
    assert wait(lambda: _states(client)["desk light"] == "on", 10, "the light on the dashboard", every=2) < 10
    device("wiz-light", "setPilot", {"state": False})
    assert wait(lambda: _states(client)["desk light"] == "off", 10, "the light off again", every=2) < 10


def test_brightness_and_colour_temperature_reach_the_light(stack: Stack, client: TestClient) -> None:
    light = next(e for e in _entities(client) if e.startswith("light."))
    body = {"entity_id": light, "brightness_pct": 40, "color_temp_kelvin": 3000}
    stack.request("POST", "/api/services/light/turn_on", json=body)
    pilot = wait_pilot(lambda p: p["temp"] == 3000)
    assert (pilot["state"], pilot["dimming"]) == (True, 40)


def wait_pilot(check: Any) -> dict[str, Any]:
    wait(lambda: bool(check(device("wiz-light", "getPilot"))), 10, "the light to change")
    return device("wiz-light", "getPilot")


def test_home_assistant_is_held_to_its_share(stack: Stack) -> None:
    """R-144, R-145, R-148, read from the running container."""
    command = ["docker", "inspect", stack.container("homeassistant")]
    found = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)[0]
    host = found["HostConfig"]
    assert (host["Memory"], host["CpusetCpus"], host["NetworkMode"] != "host") == (1024**3, "0-3", True)
    assert host["CapDrop"] == ["ALL"]
    assert [binding["HostIp"] for ports in host["PortBindings"].values() for binding in ports] == ["127.0.0.1"]


# pywizlight 0.6.7 is what Home Assistant pins; it is run in that container, not added to Jarvis.
PYWIZLIGHT = """
import asyncio, importlib.metadata, json, sys
from pywizlight import PilotBuilder, wizlight

async def main():
    found = {"version": importlib.metadata.version("pywizlight")}
    for kind, address in zip(("light", "plug"), sys.argv[1:]):
        bulb = wizlight(address)
        kind_of = await bulb.get_bulbtype()
        builder = PilotBuilder(brightness=128, colortemp=2700) if kind == "light" else PilotBuilder()
        await bulb.turn_on(builder)
        on = (await bulb.updateState())[0]
        await bulb.turn_off()
        off = (await bulb.updateState())[0]
        found[kind] = [kind_of.bulb_type.name, on.get_state(), on.get_brightness(), on.get_colortemp(), off.get_state()]
        await bulb.async_close()
    print(json.dumps(found))

asyncio.run(main())
"""


def test_the_simulators_answer_pywizlight_itself(stack: Stack) -> None:
    addresses = [stack.address(service) for _, service in DEVICES]
    printed = stack.compose("exec", "-T", "homeassistant", "python", "-c", PYWIZLIGHT, *addresses)
    found = json.loads(printed.splitlines()[-1])
    assert found["version"] == "0.6.7"
    kind, on, brightness, kelvin, off = found["light"]
    assert (kind, on, kelvin, off) == ("TW", True, 2700, False)
    assert abs(brightness - 128) <= 2  # the device keeps whole percent
    assert found["plug"][:2] == ["SOCKET", True]
    assert found["plug"][4] is False


def test_the_address_in_the_config_file_works_on_the_compose_network(stack: Stack) -> None:
    """From another container on the network, as the `jarvis` service would ask (its image is not run here)."""
    url = yaml.safe_load((ROOT / "config" / "jarvis.yaml").read_text(encoding="utf-8"))["skills"]["smarthome"]["url"]
    script = (
        "import sys, urllib.request as u;"
        "r = u.Request(sys.argv[1] + '/api/states', headers={'Authorization': 'Bearer ' + sys.stdin.read()});"
        "print(u.urlopen(r, timeout=10).status)"
    )
    command = ["docker", "exec", "-i", stack.container("wiz-light"), "python", "-I", "-c", script, url]
    done = subprocess.run(command, input=stack.token, capture_output=True, text=True, timeout=60, check=False)
    assert done.stdout.strip() == "200", done.stderr[-500:]


# Last: these stop the plug and Home Assistant.
def test_a_stopped_plug_is_never_done(stack: Stack, client: TestClient) -> None:
    stack.compose("stop", "wiz-plug")
    try:
        for command in ("is fan plug on", "turn fan plug on", "turn fan plug off", "is fan plug on"):
            result = say(client, command)
            assert result["status"] == "error", (command, result["reply"])
            assert result["reply"] in ("Fan plug is not responding.", "Fan plug is offline."), command
        wait(lambda: _states(client)["fan plug"] == "offline", 30, "offline on the dashboard", every=2)
    finally:
        stack.compose("start", "wiz-plug")
    wait(lambda: _states(client)["fan plug"] != "offline", 90, "the plug back", every=2)


def test_home_assistant_stopped(stack: Stack, client: TestClient) -> None:
    stack.compose("stop", "homeassistant")
    for command in ("turn desk light on", "turn desk light off", "is desk light on"):
        result = say(client, command)
        assert result["status"] == "error"
        assert result["reply"] in ("Home Assistant is offline.", "Home Assistant is not responding.")
    assert _states(client) == {"desk light": "offline", "fan plug": "offline"}
    assert client.get(f"{ROUTES}/entities").status_code == 503


def test_compose_has_no_host_network() -> None:
    for name in ("compose.yaml", "compose.test.yaml"):
        services = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))["services"]
        assert all(service.get("network_mode") != "host" for service in services.values())
