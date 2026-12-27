#!/usr/bin/env python3
"""Run the `models` tests inside the app's image, which alone holds the speech packages, under the machine lock.

    .venv/Scripts/python scripts/test_models.py [pytest arguments]

Model files and test downloads stay in the Docker volume `jarvis-modeltest-models`, so they are fetched once. The
container has the limits of the real one. Only the two images and the container made here are touched.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.machine_lock import run_locked  # noqa: E402

APP_IMAGE = "jarvis-modeltest-app"
TEST_IMAGE = "jarvis-modeltest"
VOLUME = "jarvis-modeltest-models"
# Read-only: what the tests need that the image does not hold.
MOUNTS = ("tests", "scripts", "pyproject.toml", "web/src")  # some tests read the page's source
INSIDE = (
    "python -m core.voice.fetch && python -m core.auth.fetch && "
    # These two folders need packages this image does not have, and hold no `models` test.
    "exec python -m pytest -m models -n 0 -p no:cacheprovider --ignore=tests/browser --ignore=tests/scripts "
    '"$@"'
)


def commands(arguments: Sequence[str]) -> list[list[str]]:
    mounts = [part for name in MOUNTS for part in ("-v", f"{ROOT / name}:/app/{name}:ro")]
    run = ["docker", "run", "--rm", "--cpuset-cpus", "0-3", "--memory", "3g", "-v", f"{VOLUME}:/models", *mounts]
    run += ["-e", "JARVIS_TEST_CACHE=/models/test-cache", TEST_IMAGE, "sh", "-c", INSIDE, "sh", *arguments]
    return [
        ["docker", "build", "-t", APP_IMAGE, str(ROOT)],
        ["docker", "build", "-t", TEST_IMAGE, "-f", str(ROOT / "tests" / "models.Dockerfile"), str(ROOT / "tests")],
        run,
    ]


def main(argv: list[str]) -> int:
    if argv[:1] != ["--locked"]:
        return run_locked([sys.executable, __file__, "--locked", *argv], "models-tests", timeout=3600)
    for command in commands(argv[1:]):
        if status := subprocess.run(command, check=False).returncode:
            return status
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
