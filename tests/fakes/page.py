"""Type into the pipeline as one open page does, so that a bare yes can answer its question (D-064, D-069)."""

from __future__ import annotations

from typing import Any
from weakref import WeakKeyDictionary

from fastapi.testclient import TestClient

from core.pipeline import Link
from tests.fakes.app import session_of

PAGE = Link()  # never closed by these tests
_on_screen: WeakKeyDictionary[TestClient, str | None] = WeakKeyDictionary()


def on_screen(client: TestClient) -> str | None:
    """The id of the question the page of `client` is showing: the one in its latest answer."""
    return _on_screen.get(client)


def say_on_page(client: TestClient, text: str) -> dict[str, Any]:
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def run() -> dict[str, Any]:
        result = await pipeline.run_text(
            text, source="typed", session=session_of(client), link=PAGE, shown=on_screen(client)
        )
        body: dict[str, Any] = result.to_json()
        return body

    assert client.portal is not None
    body: dict[str, Any] = client.portal.call(run)
    _on_screen[client] = body["confirm"] and body["confirm"]["id"]
    return body
