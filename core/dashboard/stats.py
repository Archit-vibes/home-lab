"""CPU and memory of the host, and the disk that holds the data (D-025)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import psutil

SAMPLE_SECONDS = 0.5  # long enough that one busy instant does not read as a busy machine


@dataclass(frozen=True)
class Usage:
    used_bytes: int
    total_bytes: int


@dataclass(frozen=True)
class Stats:
    cpu_percent: float
    memory: Usage
    disk: Usage


def read(data_dir: Path) -> Stats:
    """Blocks for a short sample: call it off the event loop.

    Inside a container /proc still describes the whole machine, so these are the host's numbers.
    """
    cpu = psutil.cpu_percent(interval=SAMPLE_SECONDS)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(data_dir))
    # total - available is what programs cannot have; Linux's "used" leaves out some of that.
    return Stats(cpu, Usage(memory.total - memory.available, memory.total), Usage(disk.used, disk.total))
