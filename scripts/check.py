#!/usr/bin/env python3
"""Run every check in parallel. With `--docker`, build the image beside them, then check the speech packages, start
the app and request its health.

Run it with the project's Python (see README.md). Exit status: 0 everything passed, 1 something failed.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8000
FAILURE_LINES = 60
# Modules that exist only where requirements-dev.lock was installed.
NEEDED_MODULES = ("fastapi", "mypy", "pytest", "ruff")
# Import only: no model is loaded.
SPEECH_IMPORTS = (
    "import ctranslate2, cv2, faster_whisper, kokoro_onnx, onnxruntime, piper, resemblyzer, torch, webrtcvad; "
    "assert not torch.cuda.is_available() and not cv2.cuda.getCudaEnabledDeviceCount(); "
    "cv2.FaceDetectorYN.create, cv2.FaceRecognizerSF.create; "
    "print('speech packages import together; torch', torch.__version__)"
)
# librosa loads lazily, so importing is not enough: run resemblyzer's audio preparation on a generated tone.
SPEECH_AUDIO = (
    "import numpy as np; from resemblyzer import preprocess_wav; "
    "from resemblyzer.audio import wav_to_mel_spectrogram; "
    "tone = (0.3 * np.sin(np.arange(44100) * 0.0627)).astype(np.float32); "
    "preprocess_wav(tone, source_sr=22050); "
    "print('speech audio prepared:', wav_to_mel_spectrogram(tone).shape)"
)


@dataclass(frozen=True)
class Check:
    name: str
    command: Sequence[str]
    cwd: Path = ROOT
    env: Mapping[str, str] | None = None


@dataclass(frozen=True)
class Result:
    name: str
    passed: bool
    seconds: float
    output: str


def run(check: Check) -> Result:
    started = time.monotonic()
    try:
        done = subprocess.run(
            list(check.command),
            cwd=check.cwd,
            env={**(os.environ if check.env is None else check.env), "NO_COLOR": "1"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        passed, output = done.returncode == 0, done.stdout
    except OSError as exc:
        passed, output = False, f"could not start: {exc}"
    return Result(check.name, passed, time.monotonic() - started, output)


def show(result: Result) -> None:
    print(f"{'PASS' if result.passed else 'FAIL'}  {result.name}  ({result.seconds:.1f} s)")
    lines = [line for line in result.output.splitlines() if line.strip()]
    # A pass shows its summary (the last line with a count of passes), a failure shows the end of its output.
    summary = [line for line in lines if "passed" in line][-1:] or lines[-1:]
    for line in summary if result.passed else lines[-FAILURE_LINES:]:
        # A console that cannot print a character must not hide the result.
        encoding = sys.stdout.encoding or "utf-8"
        print("      " + line.encode(encoding, errors="replace").decode(encoding))
    sys.stdout.flush()


def run_together(checks: Sequence[Check]) -> list[Result]:
    with ThreadPoolExecutor(max_workers=max(1, len(checks))) as pool:
        return list(pool.map(run, checks))


def show_all(results: Sequence[Result]) -> bool:
    for result in results:
        show(result)
    return all(result.passed for result in results)


def run_parallel(checks: Sequence[Check]) -> bool:
    return show_all(run_together(checks))


def missing_modules() -> list[str]:
    return [name for name in NEEDED_MODULES if importlib.util.find_spec(name) is None]


def checks() -> list[Check]:
    python = sys.executable
    npm = shutil.which("npm") or "npm"
    web = ROOT / "web"
    return [
        Check("ruff lint", [python, "-m", "ruff", "check", "."]),
        Check("ruff format", [python, "-m", "ruff", "format", "--check", "."]),
        Check("mypy", [python, "-m", "mypy"]),
        Check("pytest", [python, "-m", "pytest"]),
        Check("web lint", [npm, "run", "lint"], web),
        Check("web types", [npm, "run", "typecheck"], web),
        Check("web tests", [npm, "test"], web),
        Check("web build", [npm, "run", "build"], web),
    ]


def port_free(port: int) -> bool:
    """False when anything answers or holds 127.0.0.1:<port>."""
    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket() as holder:
        try:
            holder.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def fetch(path: str) -> tuple[int, str]:
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=10) as response:
        return response.status, response.read().decode()


def request_app(version: str) -> Result:
    started = time.monotonic()
    try:
        status, body = fetch("/api/health")
        page_status, page = fetch("/")
        passed = status == 200 and json.loads(body) == {"status": "ok", "version": version}
        passed = passed and page_status == 200 and '<div id="root">' in page
        output = f"GET /api/health {status} {body}; GET / {page_status}"
    except (OSError, ValueError) as exc:
        passed, output = False, f"request failed: {exc}"
    return Result("health and page", passed, time.monotonic() - started, output)


def check_with_docker(local: Sequence[Check]) -> bool:
    """Run `local` while the image builds; then check, start, ask and remove it.

    The compose project gets a name of its own, so that nothing else is touched.
    """
    if not port_free(PORT):
        show(Result("docker", False, 0, f"port {PORT} is in use; stop what you started on it and run again"))
        run_parallel(local)
        return False
    git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    version = git.stdout.strip() or "dev"
    env = {**os.environ, "JARVIS_VERSION": version}
    compose = ["docker", "compose", "-p", f"jarvis-check-{secrets.token_hex(4)}", "-f", str(ROOT / "compose.yaml")]
    in_image = [*compose, "run", "--rm", "--no-deps", "-T", "jarvis", "python", "-c"]
    speech = [
        Check("speech imports", [*in_image, SPEECH_IMPORTS], env=env),
        Check("speech audio", [*in_image, SPEECH_AUDIO], env=env),
    ]
    up = Check("container healthy", [*compose, "up", "-d", "--wait", "--wait-timeout", "90"], env=env)

    def start_and_ask() -> bool:
        if not run_parallel([Check("image build", [*compose, "build"], env=env)]):
            return False
        if not run_parallel(speech):
            return False
        if not run_parallel([up]):
            run_parallel([Check("container log (for the failure above)", [*compose, "logs", "--tail", "50"], env=env)])
            return False
        return show_all([request_app(version)])

    with ThreadPoolExecutor(max_workers=1) as background:
        checked = background.submit(run_together, local)
        try:
            passed = start_and_ask()
        finally:
            # --rmi local removes the image tag this run built; Docker's build cache stays.
            down = [*compose, "down", "--volumes", "--remove-orphans", "--rmi", "local"]
            removed = run_parallel([Check("remove", down, env=env)])
        local_passed = show_all(checked.result())
    return passed and removed and local_passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run every check.")
    parser.add_argument("--docker", action="store_true", help="also build the image, start it and request health")
    args = parser.parse_args(argv)
    if missing := missing_modules():
        print(
            f"This Python has no {', '.join(missing)}. Run the project's: .venv/Scripts/python scripts/check.py "
            "(Linux: .venv/bin/python). See README.md."
        )
        return 1
    started = time.monotonic()
    passed = check_with_docker(checks()) if args.docker else run_parallel(checks())
    print(f"{'ALL PASSED' if passed else 'FAILED'} in {time.monotonic() - started:.0f} s")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
