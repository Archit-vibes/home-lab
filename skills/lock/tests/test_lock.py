"""The lock commands end the session, as the button does."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.websockets import WebSocketDisconnect

from tests.fakes.app import running, say, session_of


@pytest.mark.parametrize("said", ["lock", "lock yourself", "lock jarvis"])
def test_typed_lock_ends_the_session(tmp_path: Path, said: str) -> None:
    with running(tmp_path) as client:
        result = say(client, said)
        assert (result["action"], result["reply"]) == ("lock.lock", "Locked.")
        assert client.post("/api/command", json={"text": "lock"}).status_code == 401


def test_over_the_socket_the_reply_comes_before_the_lock(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        headers = {"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"}
        with client.websocket_connect("/api/ws", headers=headers) as socket:
            socket.send_json({"type": "text", "id": "c1", "text": "Jarvis, lock yourself"})
            assert socket.receive_json()["reply"] == "Locked."
            assert socket.receive_json() == {"type": "locked"}
            with pytest.raises(WebSocketDisconnect):
                socket.receive_json()
        assert client.get("/api/history").status_code == 401


def test_spoken_lock_jarvis_needs_no_other_name(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        state = client.app.state  # type: ignore[attr-defined]

        async def spoken() -> str | None:
            result = await state.pipeline.run_text("Lock Jarvis.", source="voice", session=session_of(client))
            action: str | None = result.action
            return action

        assert client.portal is not None
        assert client.portal.call(spoken) == "lock.lock"
