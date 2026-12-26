"""Each test builds a temporary repository. Planted values are joined at run time so this file passes the check."""

import os
import subprocess
from pathlib import Path

import pytest

from scripts.check_secrets import line_rules, main, name_rules, scan

NOREPLY = "1+someone" + "@users.noreply.github.com"
PERSONAL = "someone" + "@" + "mail-provider.net"
TOKEN = "gh" + "p_" + "a1B2" * 9
WINDOWS_PATH = "C:" + "\\Users\\" + "someone\\project"


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env |= {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Someone",
            "GIT_AUTHOR_EMAIL": NOREPLY,
            "GIT_COMMITTER_NAME": "Someone",
            "GIT_COMMITTER_EMAIL": NOREPLY,
        }
        path.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str, **env: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.path), *args], env=self.env | env, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def commit(self, files: dict[str, str | bytes], message: str = "change", **env: str) -> str:
        for name, content in files.items():
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode() if isinstance(content, str) else content)
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "--allow-empty", "-m", message, **env)
        return self.git("rev-parse", "HEAD")

    def delete(self, name: str) -> None:
        (self.path / name).unlink()
        self.commit({}, "remove it")

    def rules(self, everything: bool = False) -> set[str]:
        return {finding.rule for finding in scan(self.path, everything)[0]}


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    repo = Repo(tmp_path / "repo")
    repo.commit(
        {
            "README.md": "Set JARVIS_HA_TOKEN= in .env. Mail a@example.com.\nPaths like /home/<name>/ are refused.\n",
            "app.py": "token: str | None = None\npassword = read_password()\n",
            ".env.example": "JARVIS_GOOGLE_CLIENT_SECRET=\n",
            "personalities/yuki/avatar.png": b"\x89PNG\r\n\x1a\n\x00\x00",
        },
        "Start\n\nCo-Authored-By: Claude <noreply" + "@anthropic.com>",
    )
    return repo


def test_clean_repository_passes(repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--repo", str(repo.path)]) == 0
    assert "passed (1 commits, 4 file versions)" in capsys.readouterr().out


def test_planted_token_is_rejected_and_never_printed(repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
    sha = repo.commit({"notes.txt": f"first line\nuse {TOKEN} here\n"})
    assert main(["--repo", str(repo.path)]) == 1
    out = capsys.readouterr().out
    assert f"{sha[:12]} notes.txt:2 github-token" in out
    assert TOKEN not in out


def test_db_file_is_rejected_even_after_deletion(repo: Repo) -> None:
    sha = repo.commit({"store/jarvis.db": b"anything"})
    repo.delete("store/jarvis.db")
    findings, commits, _ = scan(repo.path)
    assert [(f.commit, f.where, f.rule) for f in findings] == [(sha, "store/jarvis.db", "database-file")]
    assert commits == 3


def test_token_removed_later_is_still_found(repo: Repo) -> None:
    repo.commit({"a.txt": TOKEN})
    repo.commit({"a.txt": "gone"})
    assert repo.rules() == {"github-token"}


@pytest.mark.parametrize("role", ["AUTHOR", "COMMITTER"])
def test_non_noreply_commit_email_is_rejected(repo: Repo, role: str) -> None:
    repo.commit({}, **{f"GIT_{role}_EMAIL": PERSONAL})
    assert repo.rules() == {"email-not-no-reply"}


def test_example_domain_is_not_allowed_as_commit_email(repo: Repo) -> None:
    repo.commit({}, GIT_AUTHOR_EMAIL="someone" + "@example.com")
    assert repo.rules() == {"email-not-no-reply"}


@pytest.mark.parametrize(
    "path",
    [
        WINDOWS_PATH,
        "C:" + "/Users/" + "someone/project",
        "c:" + "\\\\Users\\\\" + "someone",
        "/c/" + "Users/" + "someone/project",
        "/mnt/c/" + "Users/" + "someone",
        "/home/" + "someone/project",
        "/Users/" + "someone/project",
        "projects/c--Users-" + "someone-Desktop",
    ],
)
def test_absolute_local_path_is_rejected(repo: Repo, path: str) -> None:
    repo.commit({"notes.md": f"see {path}\n"})
    assert repo.rules() == {"absolute-local-path"}


def test_commit_and_tag_messages_are_scanned(repo: Repo) -> None:
    repo.commit({}, f"built in {WINDOWS_PATH}")
    assert repo.rules() == {"absolute-local-path"}
    repo.git("tag", "-a", "v1", "-m", f"contact {PERSONAL}")
    assert repo.rules() == {"absolute-local-path", "email-address"}


def test_tagger_email_is_checked(repo: Repo) -> None:
    repo.git("tag", "-a", "v1", "-m", "release", GIT_COMMITTER_EMAIL=PERSONAL)
    assert repo.rules() == {"email-not-no-reply"}


def test_only_unpushed_commits_unless_all(repo: Repo, tmp_path: Path) -> None:
    repo.commit({"a.txt": TOKEN})
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], env=repo.env, check=True)
    repo.git("remote", "add", "origin", str(remote))
    assert repo.rules() == {"github-token"}  # the remote has nothing yet
    repo.git("push", "-q", "origin", "main")
    repo.commit({"b.txt": "fine"})
    assert repo.rules() == set()
    assert repo.rules(everything=True) == {"github-token"}


def test_unpushed_tag_outside_head_is_checked(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "side")
    repo.commit({"a.txt": TOKEN})
    repo.git("tag", "keep")
    repo.git("checkout", "-q", "main")
    repo.git("branch", "-q", "-D", "side")
    assert repo.rules() == {"github-token"}


def test_unpushed_branch_that_is_not_checked_out_is_checked(repo: Repo, tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], env=repo.env, check=True)
    repo.git("remote", "add", "origin", str(remote))
    repo.git("push", "-q", "origin", "main")
    repo.git("checkout", "-q", "-b", "side")
    repo.commit({"a.txt": TOKEN})
    repo.git("checkout", "-q", "main")
    assert repo.rules() == {"github-token"}


def test_content_added_in_a_merge_commit_is_found(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "side")
    repo.commit({"side.txt": "side"})
    repo.git("checkout", "-q", "main")
    repo.commit({"main.txt": "main"})
    repo.git("merge", "-q", "--no-commit", "side")
    repo.commit({"main.txt": TOKEN}, "merge")
    assert repo.rules() == {"github-token"}


def test_no_folder_is_skipped(repo: Repo) -> None:
    repo.commit({"tests/fakes/a.txt": TOKEN, "docs/reports/b.txt": WINDOWS_PATH, "web/node_modules/c.db": "x"})
    assert repo.rules() == {"github-token", "absolute-local-path", "database-file"}


def test_utf16_and_binary_content_are_read(repo: Repo) -> None:
    repo.commit({"ps.txt": TOKEN.encode("utf-16")})
    assert repo.rules() == {"github-token"}


def test_sqlite_header_and_big_binary(repo: Repo) -> None:
    repo.commit({"data.dat": b"SQLite format 3\x00rest", "blob": b"\x00" * 600_000})
    assert repo.rules() == {"database-file", "big-file"}


@pytest.mark.parametrize(
    ("line", "rule"),
    [
        (TOKEN, "github-token"),
        ("github_" + "pat_" + "A1" * 25, "github-token"),
        ("AI" + "za" + "b" * 35, "google-api-key"),
        ("ya" + "29." + "c" * 30, "google-oauth-token"),
        ("1/" + "/0" + "d" * 40, "google-refresh-token"),
        ("GOC" + "SPX-" + "e" * 28, "google-client-secret"),
        ("-----BEGIN " + "RSA PRIVATE KEY-----", "private-key"),
        (".".join(["ey" + "J" + "f" * 12, "ey" + "J" + "g" * 12, "h" * 20]), "jwt"),
        ("pass" + "word = " + "'hunter2hunter2'", "secret-assignment"),
        ('{"client_' + 'secret": "' + 'zz11yy22xx33"}', "secret-assignment"),
        ("JARVIS_HA_" + "TOKEN=" + "abc123def456", "secret-assignment"),
    ],
)
def test_secret_rules(line: str, rule: str) -> None:
    assert rule in set(line_rules(line, bare=True))


@pytest.mark.parametrize(
    "line",
    [
        "JARVIS_HA_TOKEN=",
        "token: ${{ secrets.TOKEN }}",
        "api_key = os.environ['API_KEY']",
        "password: <your password>",
        "secret: required when signing in",
        "token_url = 'https://oauth2.googleapis.com/token'",
        "git@github.com:owner/repo.git",
        "npm install vite@8.4.6 @types/react",
        "GET /api/users/me/home/ and https://host/Users/list",
    ],
)
def test_ordinary_lines_pass(line: str) -> None:
    assert list(line_rules(line, bare=True)) == []


@pytest.mark.parametrize(
    "path",
    [
        *[".env", ".env.local", "x/prod.env", "a.pem", "id_ed25519", "token.json", "client_secret_1.json", "v.wav"],
        *["me.jpg", "enrol/1.png", "face.npy", "m.onnx", "a.sqlite3", "a.db-wal", "a.zip", "inbox.eml"],
    ],
)
def test_risky_file_names(path: str) -> None:
    assert list(name_rules(path))


@pytest.mark.parametrize("path", [".env.example", "docs/images/plan.png", "tokens.py", "web/package-lock.json"])
def test_ordinary_file_names(path: str) -> None:
    assert list(name_rules(path)) == []


def test_not_a_repository_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--repo", str(tmp_path / "nothing")]) == 2
    assert "could not run" in capsys.readouterr().err
