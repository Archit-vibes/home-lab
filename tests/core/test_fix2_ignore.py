"""BS-35: the other private files this project could produce stay out of git and the image."""

import pytest

from tests.core.test_fix1_edge_files import git, in_image

PRIVATE = [
    "core/server.log",
    "web/vite.LOG",
    "skills/notes/jarvis.db_bak",
    "core/dump.sql",
    "config/jarvis.sql.gz",
    "core/jarvis.dump",
    "config/backup.zip",
    "skills/data.tar",
    "core/data.tar.xz",
    "core/data.tgz",
    "core/data.7z",
    "config/.envrc",
    "config/env.prod",
    "core/env.local",
    "config/x.env.local",
    "personalities/mine/voice.mov",
    "core/clip.aac",
    "core/clip.amr",
    "core/clip.CAF",
    "core/clip.3gp",
    "core/inbox.eml",
    "skills/mail/all.mbox",
    "integrations/google/token.pickle",
    "core/voices.pkl",
]
KEPT = [
    "core/db/migrations/0002_more.sql",
    "skills/notes/migrations/0002_more.sql",
    "core/logs.py",
    "core/config.py",
    "config/jarvis.yaml",
    "web/src/vite-env.d.ts",
    "skills/mail/handler.py",
]


@pytest.mark.parametrize("path", PRIVATE)
def test_private_files_stay_out(path: str) -> None:
    assert not in_image(path)
    assert git("check-ignore", "--no-index", "-q", path).returncode == 0


@pytest.mark.parametrize("path", KEPT)
def test_what_is_needed_stays_in(path: str) -> None:
    assert in_image(path)
    assert git("check-ignore", "--no-index", "-q", path).returncode == 1


def test_every_tracked_file_the_image_copies_is_still_sent_to_it() -> None:
    folders = ("core/", "config/", "skills/", "personalities/", "integrations/")
    tracked = git("ls-files", *folders).stdout.splitlines()
    assert tracked
    assert [path for path in tracked if "/tests/" not in path and not in_image(path)] == []


def test_the_example_env_file_is_tracked_and_not_ignored() -> None:
    assert git("ls-files", ".env.example").stdout.strip() == ".env.example"
    assert git("check-ignore", "--no-index", "-q", ".env.example").returncode == 1
