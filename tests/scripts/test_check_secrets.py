"""Each test builds a temporary repository. Planted values are joined at run time so this file passes the check."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts.check_secrets import file_rules, line_rules, main, name_rules, scan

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


PW = "pass" + "word"
MIXED = "Tr0" + "ub4dor"
SCRIPT = Path(__file__).parents[2] / "scripts" / "check_secrets.py"


def rules_for(path: str, content: str | bytes) -> set[str]:
    data = content.encode() if isinstance(content, str) else content
    return {rule for _, rule in file_rules(path, data)}


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("a.py", PW + ' = "correct horse battery staple"'),
        ("a.py", "PASS" + "PHRASE: str = 'correct horse battery'"),
        ("a.json", '{"' + PW + '": "it\'s a long one"}'),
        (".env.example", "JARVIS_PIN_" + "SECRET=!@#$%^&*()"),
        (".env.example", "DB_PASS" + "WORD=abcdefghijkl"),
        (".env.example", PW + "=ab#cd!efgh"),
        ("conf/app.yaml", PW + ": correcthorse"),
        ("run.sh", "export API_" + "TOKEN=abcdefghijkl"),
        ("notes.md", "set HA_" + "TOKEN=abcdefghijkl first"),
        (".env.example", "SECRET_" + "KEY=abcdefghijkl"),
        (".env.example", PW + "=$" + MIXED + "!x"),
        (".env.example", PW + "=example" + MIXED),
        ("Dockerfile", "ENV DB_PASS" + "WORD abcdefghijkl"),
    ],
)
def test_assigned_secrets_are_found(path: str, line: str) -> None:
    assert rules_for(path, line) == {"secret-assignment"}


@pytest.mark.parametrize(
    "line",
    [
        "Authorization: " + "Bearer abcdefghijklmnop",
        '{"Authorization": "' + "Bearer " + MIXED + 'xyz"}',
        "curl -H 'authorization: " + "bearer abc.def.ghi'",
        "send Bearer " + "abc123def456ghi",
    ],
)
def test_bearer_token_is_found(line: str) -> None:
    assert "bearer-token" in set(line_rules(line, bare=False))


@pytest.mark.parametrize(
    "url",
    [
        "postgres://admin:" + MIXED + "@db:5432/x",
        "redis://:" + "onlyletters@localhost",
        "https://me:" + "p@ss!word@host/path",
    ],
)
def test_password_in_a_url_is_found(url: str) -> None:
    assert "url-password" in set(line_rules(f"url = {url}", bare=False))


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("a.py", 'log("bad ' + PW + ':", "again")'),
        ("a.py", 'text = "' + PW + ': " + name + "!"'),
        ("a.py", """('{"client_' + 'secret": "' + 'made-up')"""),
        ("a.py", 'headers = {"Authorization": f"Bearer {token}"}'),
        ("a.md", "Sign in with bearer authentication. Never `Authorization: Bearer <token>`."),
        ("a.md", "A URL such as https://user:" + "pass@host.example/ or ssh://git@github.com/o/r"),
        ("a.py", 'url = f"https://{user}:{' + PW + '}@{host}:8000/a@b"'),
        ("compose.yaml", PW + ": ${DB_PASSWORD:?set it}"),
        ("compose.yaml", "token: ${{ secrets.TOKEN }}\nsecrets: inherit"),
        ("ha.yaml", PW + ": !env_var HA_PASSWORD"),
        ("run.sh", 'TOKEN="$(openssl rand -hex 32)"\nTOKEN=$OTHER_TOKEN'),
        (".env.example", "JARVIS_HA_TOKEN=<your-token>\nDB_" + "PASSWORD=changeme-please"),
        ("a.ts", "const " + PW + ' = "example-' + PW + '";'),
        ("a.py", 'Host = "127.0.0.1@' + 'evil.example"'),
        ("a.md", "- token: required, secret: whatever-this-is"),
    ],
)
def test_ordinary_code_passes(path: str, line: str) -> None:
    assert rules_for(path, line) == set()


@pytest.mark.parametrize(
    "unit",
    [
        "a",
        "password",
        'token="',
        "token=abcdefgh",
        "PASSWORD=",
        "secret: ",
        "password: a ",
        "eyJ",
        "eyJabcdefgh-",
        "github_pat_",
        "1//",
        "-----BEGIN ",
        "a.",
        "x@a.",
        "://a:",
        "://a:b",
        "bearer ",
        "authorization: ",
        "C:\\",
        "/ho" + "me/a",
        "{",
    ],
)
def test_scan_time_is_linear_per_line(unit: str) -> None:
    # A quadratic rule takes more than a minute on a line this long.
    for line in ((unit * 100_000)[:100_000] + '"', unit + " " * 100_000 + "!", "ENV " + unit * 20_000):
        started = time.perf_counter()
        list(line_rules(line, bare=True, config=True))
        list(line_rules(line, bare=True))
        assert time.perf_counter() - started < 2


def test_branch_names_are_scanned_and_not_printed(repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
    repo.git("branch", "fix/" + TOKEN)
    assert main(["--repo", str(repo.path)]) == 1
    out = capsys.readouterr().out
    assert "(ref name) github-token" in out
    assert TOKEN not in out


def test_git_notes_are_scanned_even_after_removal(repo: Repo) -> None:
    repo.git("notes", "add", "-m", f"use {TOKEN}")
    assert repo.rules() == {"github-token"}
    repo.git("notes", "remove")
    assert repo.rules(everything=True) == {"github-token"}


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be", "utf-32-le"])
def test_wide_text_without_a_bom_is_read(repo: Repo, encoding: str) -> None:
    repo.commit({"ps.txt": f"first\nuse {TOKEN}\n".encode(encoding)})
    assert [(f.line, f.rule) for f in scan(repo.path)[0]] == [(2, "github-token")]


def test_file_name_outside_the_console_encoding_is_listed(repo: Repo) -> None:
    repo.commit({"\u65e5\u672c.txt": TOKEN})
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo.path)],
        env=repo.env | {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
        capture_output=True,
        check=False,
    )
    assert done.returncode == 1, done.stderr
    assert rb"\u65e5\u672c.txt:1 github-token" in done.stdout


PNG = b"\x89PNG\r\n\x1a\n\x00\x00"


@pytest.mark.parametrize(
    ("data", "rule"),
    [
        (b"\xff\xd8\xff\xe0 jpeg", "photo-file"),
        (b"GIF89a..", "photo-file"),
        (b"\x00\x00\x00\x18ftypheic", "photo-file"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "photo-file"),
        (PNG, "image-file"),
        (b"RIFF\x00\x00\x00\x00WAVEfmt ", "audio-or-video-file"),
        (b"OggS\x00\x02", "audio-or-video-file"),
        (b"ID3\x04\x00\x00", "audio-or-video-file"),
        (b"\xff\xfb\x90\x00", "audio-or-video-file"),
        (b"\x00\x00\x00\x18ftypisom", "audio-or-video-file"),
        (b"%PDF-1.7\n", "document-file"),
        (b"PK\x03\x04[Content_Types].xml", "archive-file"),
        (b"\x1f\x8b\x08\x00", "archive-file"),
        (b"\x93NUMPY\x01\x00", "embedding-file"),
    ],
)
def test_renamed_media_and_documents_are_found_by_their_first_bytes(data: bytes, rule: str) -> None:
    assert rules_for("data/blob.dat", data) == {rule}


@pytest.mark.parametrize(
    ("path", "rule"),
    [
        ("a.pdf", "document-file"),
        ("docs/a.docx", "document-file"),
        ("a.xlsx", "document-file"),
        ("logs/app.log", "log-file"),
        ("a.avif", "photo-file"),
        ("a.pcm", "audio-or-video-file"),
        ("screenshot.png", "image-file"),
        ("docs/images/sub/a.png", "image-file"),
        ("personalities/yuki/other.png", "image-file"),
        ("web/public/avatar.png", "image-file"),
    ],
)
def test_documents_logs_and_unlisted_pngs_are_refused_by_name(path: str, rule: str) -> None:
    assert rule in set(name_rules(path))


@pytest.mark.parametrize("path", ["docs/images/home.png", "personalities/mika/avatar.png"])
def test_listed_png_paths_pass(path: str) -> None:
    assert rules_for(path, PNG) == set()


def test_a_photo_under_a_listed_png_path_is_refused() -> None:
    assert rules_for("personalities/yuki/avatar.png", b"\xff\xd8\xff\xe1") == {"photo-file"}
