import re
import shutil
from pathlib import Path

import psutil
import pytest

from core.dashboard import stats
from tests.fakes.app import history, running, say

GB = 1024**3
FIXED = stats.Stats(12.4, stats.Usage(3 * GB, 8 * GB), stats.Usage(120 * GB + GB // 2, 465 * GB))


def test_the_reply_gives_cpu_memory_and_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with running(tmp_path) as client:
        monkeypatch.setattr("jarvis_skills.server.handler.read", lambda _: FIXED)
        assert say(client, "server status")["reply"] == (
            "CPU is at 12 percent. Memory used is 3.0 of 8.0 GB. Disk used is 120.5 of 465.0 GB."
        )


def test_the_numbers_are_those_of_this_machine(tmp_path: Path) -> None:
    """R-036: within 10 points of a reading taken at the same time."""
    with running(tmp_path) as client:
        reply = say(client, "server status")["reply"]
        memory = psutil.virtual_memory()
        disk = shutil.disk_usage(tmp_path)
    found = re.fullmatch(
        r"CPU is at (\d+) percent\. Memory used is (\S+) of (\S+) GB\. .*is (\S+) of (\S+) GB\.", reply
    )
    assert found, reply
    cpu, used, total, disk_used, disk_total = (float(value) for value in found.groups())
    assert 0 <= cpu <= 100
    assert abs(used / total - (memory.total - memory.available) / memory.total) < 0.10
    assert abs(disk_used / disk_total - disk.used / disk.total) < 0.10


def test_a_failed_reading_is_said_in_plain_words(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_: Path) -> stats.Stats:
        raise OSError("private detail")

    with running(tmp_path) as client:
        monkeypatch.setattr("jarvis_skills.server.handler.read", broken)
        result = say(client, "server status")
        assert (result["status"], result["reply"]) == ("error", "Something went wrong with the server skill.")
        assert history(client)[0]["status"] == "error"
