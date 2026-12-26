"""The wave 1 stub let everyone in and kept to this machine (R-203, C-07). It is gone; these keep it gone (BS-27)."""

from pathlib import Path

import pytest
from starlette.websockets import WebSocketDisconnect

from core import auth
from core.app import create_app
from core.peers import default_gateway, is_local_peer
from tests.fakes.app import ORIGIN, local_client, settings_for

ROUTES = """Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT
eth0\t000011AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0
eth0\t00000000\t010011AC\t0003\t0\t0\t0\t00000000\t0\t0\t0
"""


async def test_the_stub_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "_state", None)  # as before any start
    assert not hasattr(auth, "IS_STUB")
    assert await auth.authenticate(None) is None
    assert await auth.authenticate("made-up") is None


def test_another_site_origin_starts(tmp_path: Path) -> None:
    create_app(settings_for(tmp_path, site_origins=("https://jarvis.example.test",)))


@pytest.mark.parametrize("peer", ["127.0.0.1", "192.168.1.7", "172.17.0.2", "8.8.8.8", "2001:db8::1"])
def test_no_peer_gets_data_without_a_session(tmp_path: Path, peer: str) -> None:
    with local_client(create_app(settings_for(tmp_path)), signed_in=False, client=(peer, 1)) as client:
        assert client.get("/api/health").status_code == 200
        for response in (client.get("/api/personalities"), client.post("/api/command", json={"text": "note x"})):
            assert (response.status_code, response.json()["error"]["code"]) == (401, "locked")
        headers = {"Origin": ORIGIN, "Host": "127.0.0.1:8000"}
        with (
            client.websocket_connect("/api/ws", headers=headers) as socket,
            pytest.raises(WebSocketDisconnect) as closed,
        ):
            socket.receive_json()
        assert closed.value.code == 4401


def test_gateway_from_the_route_table(tmp_path: Path) -> None:
    table = tmp_path / "route"
    table.write_text(ROUTES, encoding="ascii")
    assert default_gateway(table) == "172.17.0.1"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Iface\tDestination\n",
        ROUTES.replace("010011AC", "zzzzzzzz"),
        ROUTES.replace("010011AC\t0003", "010011AC\t0001"),
        ROUTES.replace("010011AC", "00000000"),
        "header\neth0 00000000\n",
    ],
)
def test_gateway_fails_closed(tmp_path: Path, text: str) -> None:
    table = tmp_path / "route"
    table.write_text(text, encoding="ascii")
    assert default_gateway(table) is None
    assert default_gateway(tmp_path / "missing") is None


def test_without_a_gateway_only_loopback_is_local() -> None:
    assert is_local_peer("127.0.0.2", None)
    assert is_local_peer("::ffff:127.0.0.1", None)
    assert not is_local_peer("172.17.0.1", None)
    assert not is_local_peer(None, "172.17.0.1")
