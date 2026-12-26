"""Writing to a running app's database from a test."""

from functools import partial
from typing import Any

from fastapi.testclient import TestClient


def execute(client: TestClient, sql: str, params: tuple[object, ...] = ()) -> None:
    app: Any = client.app
    assert client.portal is not None
    client.portal.call(partial(app.state.db.execute, sql, params))
