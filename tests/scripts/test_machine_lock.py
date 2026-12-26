"""The lock around the models, Docker and port 8000: one holder at a time, freed when its holder dies."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from core.config import ROOT
from scripts import machine_lock

SCRIPT = str(ROOT / "scripts" / "machine_lock.py")
# The venv's python.exe on Windows only starts the real one: killing it would leave the holder alive.
PYTHON: str = getattr(sys, "_base_executable", sys.executable) if os.name == "nt" else sys.executable
HOLD = "print('held', flush=True); import sys; sys.stdin.read()"


@pytest.fixture(autouse=True)
def own_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "logs" / "machine.lock"
    monkeypatch.setenv(machine_lock.LOCK_FILE, str(path))
    monkeypatch.delenv(machine_lock.HELD, raising=False)
    return path


@pytest.fixture
def holder() -> Iterator[subprocess.Popen[str]]:
    command = [PYTHON, SCRIPT, "--name", "first", "--", PYTHON, "-c", HOLD]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert process.stdin is not None and process.stdout is not None
    try:
        assert process.stdout.readline().strip() == "held"
        yield process
    finally:
        process.stdin.close()  # ends the held command, also after its wrapper was killed
        process.wait(30)
        process.stdout.close()


def test_runs_the_command_and_gives_its_exit_status() -> None:
    assert machine_lock.main(["--", sys.executable, "-c", "raise SystemExit(3)"]) == 3
    assert machine_lock.main(["--", sys.executable, "-c", ""]) == 0  # free again


def test_a_second_holder_waits_and_gives_up(holder: subprocess.Popen[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert machine_lock.run_locked([sys.executable, "-c", ""], "second", timeout=0.3, poll=0.05) == machine_lock.BUSY
    assert "held by: first pid" in capsys.readouterr().err


def test_a_killed_holder_frees_it(holder: subprocess.Popen[str]) -> None:
    holder.kill()
    holder.wait(30)
    assert machine_lock.run_locked([sys.executable, "-c", ""], "second", timeout=10, poll=0.05) == 0


def test_the_held_command_may_take_it_again() -> None:
    nested = [PYTHON, SCRIPT, "--timeout", "0.2", "--", PYTHON, "-c", ""]
    assert machine_lock.main(["--timeout", "0.2", "--", *nested]) == 0


def test_no_command_is_refused() -> None:
    with pytest.raises(SystemExit):
        machine_lock.main(["--"])
