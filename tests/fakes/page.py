"""Type into the pipeline as one open page does, so that a bare yes can answer its question (D-064)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from core.pipeline import Link
from tests.fakes.app import session_of

PAGE = Link()  # never closed by these tests


def say_on_page(client: TestClient, text: str) -> dict[str, Any]:
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]

    async def run() -> dict[str, Any]:
        result = await pipeline.run_text(text, source="typed", session=session_of(client), link=PAGE)
        body: dict[str, Any] = result.to_json()
        return body

    assert client.portal is not None
    return client.portal.call(run)
