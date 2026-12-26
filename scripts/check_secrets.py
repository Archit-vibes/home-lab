#!/usr/bin/env python3
"""Refuse to push secrets or personal data (R-154, R-155). Standard library only.

Scans every commit reachable from HEAD, local branches and local tags that is not on the remote, or with `--all`
all of history, remote-tracking branches included: each added or changed file version, commit and tag messages, and
author, committer and tagger emails.
Prints commit, file, line and rule, never the value found. Exit status: 0 clean, 1 findings, 2 could not check.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import TracebackType

MAX_BINARY_BYTES = 500 * 1024
MAX_FILE_BYTES = 5 * 1024 * 1024

# --- content rules -----------------------------------------------------------------------------------------------

SECRET_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("google-oauth-token", re.compile(r"ya29\.[0-9A-Za-z_\-]{20,}")),
    ("google-refresh-token", re.compile(r"(?<![A-Za-z0-9:/])1//[0-9A-Za-z_\-]{30,}")),
    ("google-client-secret", re.compile(r"GOCSPX-[0-9A-Za-z_\-]{20,}")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    ("aws-access-key", re.compile(r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])")),
    ("slack-token", re.compile(r"xox[abposr]-[0-9A-Za-z\-]{20,}")),
)

_SECRET_NAME = r"[A-Za-z0-9_\-]*(?:password|passwd|secret|token|api[_\-]?key|access[_\-]?key)s?(?![A-Za-z0-9_\-])[\"']?"
QUOTED_ASSIGNMENT = re.compile(_SECRET_NAME + r"\s*(?::|=|:=|=>)\s*[bfr]?([\"'])(?P<value>[^\"'\s]{8,})\1", re.I)
# Unquoted `name=value` or `name: value`, only in files where that is how values are written.
BARE_ASSIGNMENT = re.compile(_SECRET_NAME + r"\s*[:=]\s*(?P<value>[A-Za-z0-9+/_\-.=~]{8,})(?=\s|$|[,;])", re.I)
BARE_SUFFIXES = {".env", ".yaml", ".yml", ".ini", ".toml", ".cfg", ".conf", ".properties", ".sh", ".md", ".txt", ""}
PLACEHOLDER = re.compile(r"^[$<{%*]|^\.\.\.|^https?://[^@]*$|example|changeme|placeholder", re.I)

EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}")
NO_REPLY = re.compile(r"^(?:no-?reply@.+|.+@users\.noreply\.github\.com)$", re.I)
EXAMPLE_DOMAIN = re.compile(r"@(?:[A-Za-z0-9\-]+\.)*example\.(?:com|org|net)$", re.I)
NOT_EMAIL = re.compile(r"^git@github\.com$|\.(?:png|jpe?g|svg|webp)$", re.I)  # SSH remote; icon@2x.png

_USER = r"[^\\/\s\"'`<>$%{}()\[\]*?|:,;]+"
PATH_RULES: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]+Users[\\/]+" + _USER, re.I),
    re.compile(r"(?<![A-Za-z0-9_.\-])(?:/mnt)?/[a-z]/Users/" + _USER, re.I),
    re.compile(r"(?<![A-Za-z0-9_.\-])/(?:home|Users)/" + _USER + r"(?=[/\s\"'`)\]:,;]|$)"),
    re.compile(r"(?<![A-Za-z0-9])[A-Za-z]--Users-[A-Za-z0-9]+"),  # a Windows path used as a folder name
)

# --- file name rules ---------------------------------------------------------------------------------------------

AUDIO_VIDEO = "wav mp3 ogg oga opus flac m4a aac amr wma weba webm mp4 mov 3gp"
SUFFIX_RULES: dict[str, str] = {
    **dict.fromkeys([".db", ".db3", ".sqlite", ".sqlite3"], "database-file"),
    **dict.fromkeys([".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".ppk"], "key-file"),
    **dict.fromkeys(
        [f".{extension}" for extension in AUDIO_VIDEO.split()],
        "audio-or-video-file",
    ),
    **dict.fromkeys([".jpg", ".jpeg", ".heic", ".heif", ".bmp", ".tif", ".tiff", ".webp", ".gif"], "photo-file"),
    **dict.fromkeys([".npy", ".npz", ".pkl", ".pickle", ".emb"], "embedding-file"),
    **dict.fromkeys(
        [".onnx", ".pt", ".pth", ".ckpt", ".safetensors", ".gguf", ".tflite", ".h5", ".pb", ".bin"], "model-file"
    ),
    **dict.fromkeys([".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"], "archive-file"),
    **dict.fromkeys([".eml", ".mbox", ".ics"], "mail-or-calendar-file"),
}
FACE_WORDS = re.compile(r"face|enrol|selfie|photo|camera|snapshot|capture", re.I)
KEY_NAMES = re.compile(
    r"^(?:id_(?:rsa|dsa|ecdsa|ed25519)|\.netrc)$|^(?:credentials|client_secret|.*token).*\.json$", re.I
)


def name_rules(path: str) -> Iterator[str]:
    """Rules broken by the file's name alone."""
    name = PurePosixPath(path).name.lower()
    suffix = PurePosixPath(name).suffix
    if suffix in SUFFIX_RULES:
        yield SUFFIX_RULES[suffix]
    elif re.search(r"\.(?:db|sqlite3?)-(?:wal|shm|journal)$", name):
        yield "database-file"
    if (name == ".env" or name.startswith(".env.") or name.endswith(".env")) and name != ".env.example":
        yield "env-file"
    if KEY_NAMES.match(name):
        yield "key-or-token-file"
    if suffix == ".png" and FACE_WORDS.search(path):
        yield "face-image-file"
    if "embedding" in name and suffix in (".json", ".csv", ".txt", ".dat"):
        yield "embedding-file"


def _email_allowed(address: str, in_content: bool) -> bool:
    if NO_REPLY.match(address):
        return True
    return in_content and bool(EXAMPLE_DOMAIN.search(address) or NOT_EMAIL.search(address))


def line_rules(line: str, bare: bool) -> Iterator[str]:
    """Rules broken by one line of content. `bare` also reads unquoted assignments."""
    for rule, pattern in SECRET_RULES:
        if pattern.search(line):
            yield rule
    values = [m.group("value") for m in QUOTED_ASSIGNMENT.finditer(line)]
    if bare:
        # A bare value needs a letter and a digit, so that prose such as "token: required" passes.
        values += [
            value
            for m in BARE_ASSIGNMENT.finditer(line)
            if re.search(r"\d", value := m.group("value")) and re.search(r"[A-Za-z]", value)
        ]
    if any(not PLACEHOLDER.search(value) for value in values):
        yield "secret-assignment"
    if any(not _email_allowed(m.group(), in_content=True) for m in EMAIL.finditer(line)):
        yield "email-address"
    if any(pattern.search(line) for pattern in PATH_RULES):
        yield "absolute-local-path"


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8", errors="replace")


def content_rules(data: bytes, bare: bool) -> Iterator[tuple[int, str]]:
    for number, line in enumerate(_decode(data).split("\n"), start=1):
        for rule in line_rules(line.rstrip("\r"), bare):
            yield number, rule


def file_rules(path: str, data: bytes) -> Iterator[tuple[int | None, str]]:
    """Every (line, rule) a file version breaks. Line is None for rules about the file as a whole."""
    for rule in name_rules(path):
        yield None, rule
    if data.startswith(b"SQLite format 3\x00"):
        yield None, "database-file"
    if len(data) > MAX_FILE_BYTES or (len(data) > MAX_BINARY_BYTES and b"\x00" in data[:8000]):
        yield None, "big-file"
    name = PurePosixPath(path).name.lower()
    bare = PurePosixPath(name).suffix in BARE_SUFFIXES or name.startswith((".env", "dockerfile"))
    yield from content_rules(data, bare)
    # The path itself is pushed too.
    for rule in line_rules(path, bare=False):
        yield None, rule


# --- git ---------------------------------------------------------------------------------------------------------


class GitError(Exception):
    pass


@dataclass(frozen=True)
class Finding:
    commit: str
    where: str
    line: int | None
    rule: str

    def __str__(self) -> str:
        place = self.where if self.line is None else f"{self.where}:{self.line}"
        return f"{self.commit[:12]} {place} {self.rule}"


def git(repo: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), *args], capture_output=True, check=False)
    if done.returncode != 0:
        raise GitError(f"git {args[0]} failed: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


class Objects:
    """One `git cat-file --batch` process for reading objects."""

    def __init__(self, repo: Path) -> None:
        self._process = subprocess.Popen(
            ["git", "--no-replace-objects", "-C", str(repo), "cat-file", "--batch"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )

    def __enter__(self) -> Objects:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._process.communicate()

    def read(self, sha: str) -> tuple[str, bytes]:
        stdin, stdout = self._process.stdin, self._process.stdout
        assert stdin is not None and stdout is not None
        stdin.write(f"{sha}\n".encode())
        stdin.flush()
        header = stdout.readline().split()
        if len(header) != 3:
            raise GitError(f"cannot read object {sha}")
        data = stdout.read(int(header[2]) + 1)[:-1]
        return header[1].decode(), data


def commits_to_check(repo: Path, everything: bool, remote: str) -> list[str]:
    # Any local branch can be pushed, checked out or not.
    revisions = ["HEAD", "--branches", "--tags"]
    if everything:
        revisions.append("--remotes")
    else:
        # Without such a remote nothing is excluded, so all of history is checked.
        revisions += ["--not", f"--remotes={remote}"]
    return git(repo, "rev-list", "--reverse", *revisions, "--").decode().split()


def changed_files(repo: Path, commit: str) -> Iterator[tuple[str, str]]:
    """(path, blob) for every file version the commit adds or changes. A merge gives what differs from all parents."""
    raw = git(repo, "diff-tree", "-r", "-c", "--root", "--no-commit-id", "--no-renames", "--no-abbrev", "-z", commit)
    tokens = iter(raw.split(b"\x00"))
    for meta in tokens:
        if not meta.startswith(b":"):
            continue
        path = next(tokens).decode("utf-8", errors="replace")
        parents = len(meta) - len(meta.lstrip(b":"))
        fields = meta[parents:].decode().split()
        mode, blob = fields[parents], fields[2 * parents + 1]
        if mode not in ("000000", "160000"):  # deleted, submodule
            yield path, blob


def _parse_object(data: bytes) -> tuple[dict[str, str], str]:
    """Split a commit or tag object into its identity headers and the text to scan as a message."""
    head, _, message = _decode(data).partition("\n\n")
    identities: dict[str, str] = {}
    extra: list[str] = []
    in_mergetag = False
    for line in head.split("\n"):
        if line.startswith(" "):
            if in_mergetag:
                extra.append(line[1:])
            continue
        key, _, value = line.partition(" ")
        in_mergetag = key == "mergetag"
        if key in ("author", "committer", "tagger"):
            identities[key] = value
    return identities, "\n".join([message, *extra])


def object_findings(sha: str, data: bytes, label: str) -> Iterator[Finding]:
    """Findings in a commit or annotated tag: identities and message."""
    identities, message = _parse_object(data)
    for who, value in identities.items():
        address = re.search(r"<([^<>]*)>", value)
        if address is None or not _email_allowed(address.group(1), in_content=False):
            yield Finding(sha, f"({who})", None, "email-not-no-reply")
        for rule in line_rules(value.split("<")[0], bare=False):
            yield Finding(sha, f"({who} name)", None, rule)
    for number, rule in content_rules(message.encode(), bare=True):
        yield Finding(sha, f"({label} message)", number, rule)


class Scanner:
    def __init__(self, repo: Path, objects: Objects) -> None:
        self.repo = repo
        self.objects = objects
        self.seen: set[tuple[str, str]] = set()
        self.findings: list[Finding] = []

    def file(self, commit: str, path: str, blob: str) -> None:
        if (path, blob) in self.seen:
            return
        self.seen.add((path, blob))
        _, data = self.objects.read(blob)
        found = list(dict.fromkeys(file_rules(path, data)))
        # Never print a path that is itself the problem.
        shown = "<path withheld>" if any(line_rules(path, bare=False)) else path
        self.findings += [Finding(commit, shown, line, rule) for line, rule in found]

    def commit(self, sha: str) -> None:
        _, data = self.objects.read(sha)
        self.findings += object_findings(sha, data, "commit")
        for path, blob in changed_files(self.repo, sha):
            self.file(sha, path, blob)

    def tags(self) -> None:
        """Every annotated tag, and any tag that points straight at a file or a tree."""
        refs = git(self.repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/tags").decode()
        for line in refs.splitlines():
            sha, _, ref = line.partition(" ")
            tag = sha
            kind, data = self.objects.read(sha)
            while kind == "tag":
                self.findings += object_findings(tag, data, "tag")
                sha = data.split(b"\n", 1)[0].split()[1].decode()
                kind, data = self.objects.read(sha)
            name = ref.removeprefix("refs/tags/")
            self.findings += [Finding(tag, "(tag name)", None, rule) for rule in line_rules(name, bare=False)]
            if kind == "blob":
                self.file(tag, name, sha)
            elif kind == "tree":
                for entry in git(self.repo, "ls-tree", "-r", "-z", sha).split(b"\x00"):
                    if entry:
                        meta, _, path = entry.partition(b"\t")
                        _, entry_kind, blob = meta.decode().split()
                        if entry_kind == "blob":
                            self.file(tag, path.decode("utf-8", errors="replace"), blob)


def scan(repo: Path, everything: bool = False, remote: str = "origin") -> tuple[list[Finding], int, int]:
    """Return the findings, the number of commits and the number of file versions checked."""
    commits = commits_to_check(repo, everything, remote)
    with Objects(repo) as objects:
        scanner = Scanner(repo, objects)
        for sha in commits:
            scanner.commit(sha)
        scanner.tags()
    return scanner.findings, len(commits), len(scanner.seen)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check what is about to be pushed for secrets and personal data.")
    parser.add_argument("--all", action="store_true", help="check all of history, not only unpushed commits")
    parser.add_argument("--remote", default="origin", help="the remote that is pushed to (default: origin)")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository to check (default: here)")
    args = parser.parse_args(argv)
    try:
        findings, commits, files = scan(args.repo, args.all, args.remote)
    except (GitError, OSError) as exc:
        print(f"secrets check could not run: {exc}", file=sys.stderr)
        return 2
    for finding in findings:
        print(finding)
    verdict = f"FAILED: {len(findings)} finding(s)" if findings else "passed"
    print(f"secrets check {verdict} ({commits} commits, {files} file versions)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
