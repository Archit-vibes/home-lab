"""A simulated WiZ tunable-white light or plug: the local UDP protocol, standard library only, so that
`compose.test.yaml` can run it in a plain Python image (docs/research/wave-0.md section 4). It is not a real device.

    python wiz.py --kind light --mac a8bb50000001

Changes, including ones made by another client, are pushed to whoever registered (`syncPilot` to port 38900).
`--no-push` accepts the registration and then sends nothing, as when a push cannot reach Home Assistant.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import socket
from dataclasses import dataclass, field
from typing import Any, Literal

PORT = 38899
PUSH_PORT = 38900
MODULES = {"light": "ESP01_SHTW1C_31", "plug": "ESP25_SOCKET_01"}  # the middle part picks the type
FIRMWARE = "1.25.0"
KELVIN = (2200, 6500)
DIMMING = (10, 100)
RSSI = -55

Address = tuple[str, int]
Message = dict[str, Any]


@dataclass
class WizDevice:
    """The device's state and its answer to each message."""

    kind: Literal["light", "plug"]
    mac: str
    push: bool = True
    state: bool = False
    temp: int = 4000
    dimming: int = 100
    listener: str | None = field(default=None, init=False)  # the address that asked for pushes

    def pilot(self) -> Message:
        result: Message = {"mac": self.mac, "rssi": RSSI, "state": self.state}
        if self.kind == "light":
            result |= {"sceneId": 0, "temp": self.temp, "dimming": self.dimming}
        return result

    def handle(self, data: bytes, sender: Address) -> list[tuple[bytes, Address]]:
        """The datagrams to send in return. Anything that is not a request is ignored."""
        try:
            request = json.loads(data)
            method = request["method"]
            params = request.get("params") or {}
            if not isinstance(method, str) or not isinstance(params, dict):
                return []
        except (ValueError, TypeError, KeyError, RecursionError):
            return []
        before = self.pilot()
        out = [(self._reply(method, params), sender)]
        if self.push and self.listener and self.pilot() != before:
            sync = {"method": "syncPilot", "env": "pro", "params": self.pilot() | {"src": "udp"}}
            out.append((json.dumps(sync).encode(), (self.listener, PUSH_PORT)))
        return out

    def _reply(self, method: str, params: Message) -> bytes:
        result: Message | None = None
        error = {"code": -32601, "message": "Method not found"}
        match method:
            case "getSystemConfig":
                result = {"mac": self.mac, "moduleName": MODULES[self.kind], "fwVersion": FIRMWARE, "homeId": 1}
            case "getModelConfig" if self.kind == "light":
                result = {"cctRange": [KELVIN[0], 2700, KELVIN[1], KELVIN[1]], "minDimLevel": DIMMING[0]}
            case "getUserConfig":
                # pywizlight asks a plug too, and Home Assistant fails to add one that has no such method (seen).
                result = {"extRange": list(KELVIN)} if self.kind == "light" else {}
            case "getPilot":
                result = self.pilot()
            case "setPilot":
                if self._set(params):
                    result = {"success": True}
                else:
                    error = {"code": -32602, "message": "Invalid params"}
            case "registration":
                phone = params.get("phoneIp")
                if params.get("register") and isinstance(phone, str):
                    self.listener = phone
                result = {"mac": self.mac, "success": True}
        reply: Message = {"method": method, "env": "pro"}
        reply |= {"error": error} if result is None else {"result": result}
        return json.dumps(reply).encode()

    def _set(self, params: Message) -> bool:
        """Take every value of `params` or none of them."""
        allowed = {"state": (False, True)} | ({"temp": KELVIN, "dimming": DIMMING} if self.kind == "light" else {})
        changes: Message = {}
        for key, value in params.items():
            if key not in allowed:
                if key in ("temp", "dimming", "r", "g", "b", "c", "w"):
                    return False  # this device has no such thing
                continue  # sceneId, speed and the like
            low, high = allowed[key]
            if type(value) is not type(low) or not low <= value <= high:
                return False
            changes[key] = value
        # A real bulb switches on when it is given a colour or a level.
        if changes and "state" not in changes:
            changes["state"] = True
        for key, value in changes.items():
            setattr(self, key, value)
        return True


def serve(device: WizDevice, sock: socket.socket) -> None:
    """Answer until the socket is closed."""
    while True:
        try:
            data, sender = sock.recvfrom(4096)
        except ConnectionResetError:  # Windows: an earlier reply found nobody listening
            continue
        except OSError:
            return
        for datagram, address in device.handle(data, sender):
            with contextlib.suppress(OSError):  # a push that cannot be delivered is lost, as on a real network
                sock.sendto(datagram, address)


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulated WiZ device.")
    parser.add_argument("--kind", choices=sorted(MODULES), required=True)
    parser.add_argument("--mac", required=True, help="12 hex digits, different for every device")
    parser.add_argument("--push", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    device = WizDevice(args.kind, args.mac, push=args.push)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", PORT))  # inside a test container
        print(f"simulated WiZ {args.kind} on UDP {PORT}, push {'on' if device.push else 'off'}", flush=True)
        serve(device, sock)


if __name__ == "__main__":
    main()
