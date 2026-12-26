"""The wave 1 auth stub lets everyone in. These tests keep it on this machine and make sure it goes (R-203, C-07)."""

from pathlib import Path

import pytest
from starlette.websockets import WebSocketDisconnect

from core import auth, middleware
from core.app import create_app
from core.config import ROOT
from core.peers import default_gateway, is_local_peer
from tests.fakes.app import ORIGIN, local_client, settings_for

ROUTES = """Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT
eth0\t000011AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0
eth0\t00000000\t010011AC\t0003\t0\t0\t0\t00000000\t0\t0\t0
"""


async def stub_is_overdue(root: Path) -> str | None:
    """Why the build must stop: wave 2 is reported done and the stub is still here. Otherwise None."""
    if not (root / "docs" / "reports" / "wave-2" / "summary.md").exists():
        return None
    if not auth.IS_STUB and await auth.authenticate(None) is None:
        return None
    return (
        "Wave 2 is reported done (docs/reports/wave-2/summary.md) but core.auth is still the wave 1 stub that "
        "unlocks without a face or PIN. Replace it: anyone who reaches the app can use it (R-203, C-07)."
    )


async def test_the_stub_is_gone_once_wave_2_is_done() -> None:
    reason = await stub_is_overdue(ROOT)
    assert reason is None, reason


async def test_the_trigger_fires(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "IS_STUB", True)
    assert await stub_is_overdue(tmp_path) is None
    (tmp_path / "docs" / "reports" / "wave-2").mkdir(parents=True)
    (tmp_path / "docs" / "reports" / "wave-2" / "summary.md").write_text("done", encoding="utf-8")
    assert "stub" in (await stub_is_overdue(tmp_path) or "")

    async def nobody(token: str | None) -> None:
        return None

    # Turning the flag off alone is not enough while everyone is still let in, nor is the other way round.
    monkeypatch.setattr(auth, "IS_STUB", False)
    monkeypatch.setattr(auth, "authenticate", lambda token: _session())
    assert await stub_is_overdue(tmp_path)
    monkeypatch.setattr(auth, "authenticate", nobody)
    assert await stub_is_overdue(tmp_path) is None
    monkeypatch.setattr(auth, "IS_STUB", True)
    assert await stub_is_overdue(tmp_path)


async def _session() -> auth.Session:
    return auth.Session("anyone", None)


@pytest.mark.parametrize(
    "origins",
    [("https://jarvis.example.test",), ("http://127.0.0.1:8000", "http://192.168.1.5:8000")],
)
def test_refuses_to_start_for_another_machine(tmp_path: Path, origins: tuple[str, ...]) -> None:
    with pytest.raises(RuntimeError, match="no unlock"):
        create_app(settings_for(tmp_path, site_origins=origins))


def test_another_origin_is_fine_once_the_stub_is_gone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "IS_STUB", False)
    create_app(settings_for(tmp_path, site_origins=("https://jarvis.example.test",)))


@pytest.mark.parametrize("peer", ["192.168.1.7", "172.17.0.2", "8.8.8.8", "2001:db8::1", "testclient"])
def test_other_peers_are_refused(tmp_path: Path, peer: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(middleware, "default_gateway", lambda: "172.17.0.1")
    with local_client(create_app(settings_for(tmp_path)), client=(peer, 1)) as client:
        for response in (client.get("/api/health"), client.post("/api/command", json={"text": "note x"})):
            assert response.status_code == 403
        forwarded = client.get("/api/health", headers={"X-Forwarded-For": "127.0.0.1"})
        assert forwarded.status_code == 403
        headers = {"Origin": ORIGIN, "Host": "127.0.0.1:8000"}
        with (
            client.websocket_connect("/api/ws", headers=headers) as socket,
            pytest.raises(WebSocketDisconnect) as closed,
        ):
            socket.receive_json()
        assert closed.value.code == 4403


@pytest.mark.parametrize("peer", ["127.0.0.1", "::1", "172.17.0.1"])
def test_this_machine_is_let_in(tmp_path: Path, peer: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(middleware, "default_gateway", lambda: "172.17.0.1")
    with local_client(create_app(settings_for(tmp_path)), client=(peer, 1)) as client:
        assert client.get("/api/health").status_code == 200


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
