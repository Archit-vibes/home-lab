"""The simulated WiZ devices, message by message. The `docker` test checks them against Home Assistant itself."""

from __future__ import annotations

import json
import socket
import threading
from typing import Any

import pytest

from tests.fakes.wiz import PUSH_PORT, WizDevice, serve

PHONE = ("10.0.0.2", 40000)


def ask(device: WizDevice, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    out = device.handle(json.dumps({"method": method, "params": params or {}}).encode(), PHONE)
    assert out[0][1] == PHONE
    reply: dict[str, Any] = json.loads(out[0][0])
    assert reply["method"] == method
    return reply


def light() -> WizDevice:
    return WizDevice("light", "a8bb50000001")


def plug() -> WizDevice:
    return WizDevice("plug", "a8bb50000002")


def test_identity() -> None:
    assert ask(light(), "getSystemConfig")["result"]["moduleName"] == "ESP01_SHTW1C_31"
    assert ask(plug(), "getSystemConfig")["result"]["moduleName"] == "ESP25_SOCKET_01"
    assert ask(light(), "getModelConfig")["result"]["cctRange"] == [2200, 2700, 6500, 6500]
    assert ask(light(), "getUserConfig")["result"] == {"extRange": [2200, 6500]}
    assert ask(plug(), "getUserConfig")["result"] == {}  # pywizlight needs it to add a plug
    assert ask(plug(), "getModelConfig")["error"]["code"] == -32601
    assert ask(plug(), "getPower")["error"]["code"] == -32601


def test_on_off_brightness_and_temperature() -> None:
    device = light()
    assert ask(device, "setPilot", {"state": True})["result"] == {"success": True}
    assert ask(device, "getPilot")["result"]["state"] is True
    ask(device, "setPilot", {"state": False})
    ask(device, "setPilot", {"dimming": 40, "temp": 3000})  # a level switches it on
    pilot = ask(device, "getPilot")["result"]
    assert (pilot["state"], pilot["dimming"], pilot["temp"]) == (True, 40, 3000)
    assert "temp" not in ask(plug(), "getPilot")["result"]


@pytest.mark.parametrize(
    ("make", "params"),
    [
        (light, {"state": "on"}),
        (light, {"state": True, "dimming": 5}),
        (light, {"temp": 9000}),
        (light, {"r": 255}),
        (plug, {"state": True, "dimming": 50}),
    ],
)
def test_a_bad_value_changes_nothing(make: Any, params: dict[str, Any]) -> None:
    device = make()
    before = device.pilot()
    assert ask(device, "setPilot", params)["error"]["code"] == -32602
    assert device.pilot() == before


@pytest.mark.parametrize("data", [b"", b"test", b"[1]", b"{}", b'{"method": 5}', b'{"method":"x","params":[1]}'])
def test_junk_is_ignored(data: bytes) -> None:
    assert light().handle(data, PHONE) == []


def test_every_change_is_pushed_to_whoever_registered() -> None:
    device = plug()
    ask(device, "registration", {"register": True, "phoneIp": "10.0.0.9"})
    other = ("10.0.0.3", 5000)
    out = device.handle(b'{"method":"setPilot","params":{"state":true}}', other)
    assert [address for _, address in out] == [other, ("10.0.0.9", PUSH_PORT)]
    sync = json.loads(out[1][0])
    assert (sync["method"], sync["params"]["state"], sync["params"]["mac"]) == ("syncPilot", True, "a8bb50000002")
    assert len(device.handle(b'{"method":"setPilot","params":{"state":true}}', other)) == 1  # no change


def test_push_off_accepts_the_registration_and_stays_quiet() -> None:
    device = WizDevice("plug", "a8bb50000002", push=False)
    assert ask(device, "registration", {"register": True, "phoneIp": "10.0.0.9"})["result"]["success"]
    assert len(device.handle(b'{"method":"setPilot","params":{"state":true}}', PHONE)) == 1


def test_over_udp() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    thread = threading.Thread(target=serve, args=(light(), server), daemon=True)
    thread.start()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(5)
        client.sendto(b"junk", server.getsockname())
        client.sendto(b'{"method":"getPilot","params":{}}', server.getsockname())
        assert json.loads(client.recv(4096))["result"]["state"] is False
    server.close()
    thread.join(5)
    assert not thread.is_alive()
