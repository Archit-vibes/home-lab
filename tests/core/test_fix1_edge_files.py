"""What stays out of git and of the image (BS-30), and what the deploy files set (BS-25)."""

from __future__ import annotations

import re
import subprocess

import pytest
import yaml

from core import ws
from core.config import ROOT, LimitsConfig

SECRETS = [
    "core/id_rsa",
    "core/id_ed25519",
    "config/server.p12",
    "config/server.PFX",
    "core/server.PEM",
    "skills/x/private.Key",
    "config/TOKEN.JSON",
    "config/google_token.json",
    "config/prod.env",
    "core/.ENV",
    "config/secrets.yaml",
    "config/Client_Secret_1.json",
    "config/CREDENTIALS.json",
    "core/jarvis.db.bak",
    "config/JARVIS.DB",
    "core/me.jpg",
    "config/me.JPEG",
    "skills/x/me.png",
    "personalities/x/holiday.heic",
    "core/face.npy",
    "config/voices.NPZ",
    "config/sample.wav",
]
KEPT = [
    "personalities/jarvis/avatar.png",
    "personalities/mine/avatar.png",
    "config/jarvis.yaml",
    "core/config.py",
    "core/db/migrations/0001_core.sql",
    "web/public/icons/192.png",
    "web/src/main.tsx",
]


def git(*arguments: str) -> subprocess.CompletedProcess[str]:
    # Matched as on Linux, so that a capital letter cannot slip past there.
    command = ["git", "-c", "core.ignorecase=false", *arguments]
    return subprocess.run(command, cwd=ROOT, capture_output=True, encoding="utf-8", check=False)


def _regex(pattern: str) -> str:
    parts = re.split(r"(\*\*/|\*\*|\*|\?|\[[^\]]*\])", pattern)
    wild = {"**/": "(.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return "".join(wild.get(part, part if part.startswith("[") else re.escape(part)) for part in parts)


def in_image(path: str) -> bool:
    """Docker's rule: the last pattern that matches the path, or a folder above it, decides."""
    kept = True
    steps = path.split("/")
    prefixes = ["/".join(steps[: count + 1]) for count in range(len(steps))]
    for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        rule = re.compile(_regex(line.removeprefix("!")))
        if any(rule.fullmatch(prefix) for prefix in prefixes):
            kept = line.startswith("!")
    return kept


@pytest.mark.parametrize("path", SECRETS)
def test_secrets_and_personal_files_stay_out_of_the_image_and_git(path: str) -> None:
    assert not in_image(path)
    assert git("check-ignore", "--no-index", "-q", path).returncode == 0


@pytest.mark.parametrize("path", KEPT)
def test_what_the_app_needs_is_kept(path: str) -> None:
    assert in_image(path)
    assert git("check-ignore", "--no-index", "-q", path).returncode == 1


def test_the_example_env_file_and_the_report_pictures_are_not_ignored() -> None:
    for path in (".env.example", "docs/images/chart.png"):
        assert git("check-ignore", "--no-index", "-q", path).returncode == 1, path


def test_no_tracked_file_is_ignored() -> None:
    listed = git("ls-files", "-ci", "--exclude-standard")
    assert (listed.returncode, listed.stdout) == (0, "")


def test_the_server_flags_of_the_image_and_the_readme() -> None:
    command = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()[-1]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    plain = next(line for line in readme.splitlines() if line.startswith("uvicorn core.main:build_app"))
    for flags in (command.replace('", "', " "), plain):
        assert "--no-proxy-headers" in flags
        assert f"--ws-max-size {ws.MAX_FRAME_BYTES}" in flags
        assert "--http core.main:Connections" in flags
        assert "--ws-ping-timeout 120" in flags  # or slow links lose spoken replies


def test_the_limits_fit_beside_the_models() -> None:
    """3 GiB of memory, up to 2 of them for the models: what clients can pin stays well under the rest."""
    limits = LimitsConfig()
    held = (
        2 * limits.open_body_bytes  # a body is copied once before the app reads it
        + 2 * limits.open_clips * limits.clip_bytes
        + (limits.connections + 8) * ws.MAX_FRAME_BYTES
    )
    assert held < 256 * 1024 * 1024
    jarvis = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))["services"]["jarvis"]
    assert jarvis["memswap_limit"] == jarvis["mem_limit"]  # no swap: over the limit is a restart, not a crawl
