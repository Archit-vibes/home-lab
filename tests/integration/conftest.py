from __future__ import annotations

from collections.abc import Generator, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from tests.integration.harness import Server
from tests.integration.service import Service

PASSED = pytest.StashKey[bool]()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Spread the tests that start a server of their own evenly among this folder's others.

    pytest-xdist hands out runs of neighbouring tests, so one worker would get most of the slow ones and finish last.
    Tests of other folders keep their places.
    """
    here = Path(__file__).parent
    places = [index for index, item in enumerate(items) if here in item.path.parents]
    groups: tuple[list[pytest.Item], list[pytest.Item]] = ([], [])
    for index in places:
        groups["stopped" in getattr(items[index], "fixturenames", ())].append(items[index])
    placed = [((n + 0.5) / len(group), item) for group in groups for n, item in enumerate(group)]
    placed.sort(key=lambda pair: pair[0])
    for index, (_, item) in zip(places, placed, strict=True):
        items[index] = item


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if report.when == "call":
        item.stash[PASSED] = report.passed
    return report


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
    """A server of the test's own: for stopping, killing, loading, or reading the whole log."""
    return stopped.start()


@dataclass
class _Shared:
    """The running server, or none before the first test and after one that left it in doubt."""

    service: Service
    server: Server | None = None
    tables: dict[str, list[tuple[Any, ...]]] = field(default_factory=dict)

    def drop(self) -> None:
        if self.server:
            self.server.close()
            self.server = None


@pytest.fixture(scope="session")
def _shared() -> Iterator[_Shared]:
    with Service() as service:
        held = _Shared(service)
        try:
            yield held
        finally:
            held.drop()


@pytest.fixture
def shared(
    request: pytest.FixtureRequest, _shared: _Shared, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Server]:
    """A running server as good as new, in one process for all tests of this worker that leave it well.

    It is put back after each test, and replaced after a failed one.
    """
    if _shared.server is None:
        server = Server(tmp_path_factory.mktemp("shared") / "jarvis")
        server.config["skills"]["lab"]["service"] = _shared.service.url
        _shared.server = server  # before it starts, so that it is closed whatever happens
        try:
            server.start()
            assert server.http.get("/api/health").status_code == 200
            _shared.tables = server.tables()
        except BaseException:
            _shared.drop()
            raise
    server = _shared.server
    well = False
    try:
        yield server
        if request.node.stash.get(PASSED, False):
            server.put_back(_shared.tables)
            well = True
    finally:
        if not well:
            _shared.drop()


@pytest.fixture
def shared_service(_shared: _Shared, shared: Server) -> Service:
    """The outside service that the shared server asks, with nothing asked yet."""
    _shared.service.requests.clear()
    _shared.service.asked.clear()
    return _shared.service


@pytest.fixture
def service() -> Iterator[Service]:
    with Service() as running:
        yield running
