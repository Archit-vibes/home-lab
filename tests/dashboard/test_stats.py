"""R-109 and AC-05: the readings behind the graphs, and the last backup beside them."""

import shutil
from pathlib import Path

import psutil
import pytest

from tests.dashboard.database import execute
from tests.fakes.app import running

SET = (
    "INSERT INTO settings (key, value) VALUES ('backup_last', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value"
)


def test_stats_are_those_of_this_machine(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        body = client.get("/api/stats").json()
        memory = psutil.virtual_memory()
        disk = shutil.disk_usage(tmp_path)
    assert set(body) == {"cpu_percent", "memory", "disk", "backup"}
    assert 0 <= body["cpu_percent"] <= 100
    assert body["memory"]["total_bytes"] == memory.total
    assert abs(body["memory"]["used_bytes"] - (memory.total - memory.available)) < memory.total / 10
    assert body["disk"]["total_bytes"] == disk.total
    assert abs(body["disk"]["used_bytes"] - disk.used) < disk.total / 10
    assert body["backup"] is None


@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        ('{"at": "2027-01-01T04:30:00Z", "ok": false}', {"at": "2027-01-01T04:30:00Z", "ok": False}),
        ("not json", None),
        ("[1]", None),
        ('{"ok": true}', None),
    ],
)
def test_the_stored_backup_result_is_shown(tmp_path: Path, stored: str, shown: object) -> None:
    with running(tmp_path) as client:
        execute(client, SET, (stored,))
        assert client.get("/api/stats").json()["backup"] == shown
