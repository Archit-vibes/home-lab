from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.integration.harness import Server
from tests.integration.service import Service


@pytest.fixture
def stopped(tmp_path: Path) -> Iterator[Server]:
    """Folders ready to change before the first `start()`."""
    server = Server(tmp_path / "jarvis")
    try:
        yield server
    finally:
        server.close()


@pytest.fixture
def server(stopped: Server) -> Server:
    return stopped.start()


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    """One server for a module's small tests: they store no notes and use names of their own."""
    server = Server(tmp_path_factory.mktemp("shared") / "jarvis")
    try:
        yield server.start()
    finally:
        server.close()


@pytest.fixture
def service() -> Iterator[Service]:
    with Service() as running:
        yield running
