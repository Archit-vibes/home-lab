#!/usr/bin/env python3
"""Refuse to push secrets or personal data (R-154, R-155). Standard library only.

Scans every commit reachable from HEAD, local branches, tags and notes that is not on the remote, or with `--all`
all of history, remote-tracking branches included: each added or changed file version, commit and tag messages, ref
names, and author, committer and tagger emails.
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
    # Starts only at the start of a run and never backtracks into it, so that a long line stays quick.
    (
        "jwt",
        re.compile(
            r"(?<![A-Za-z0-9_\-])(?=[A-Za-z0-9_\-]*?eyJ[A-Za-z0-9_\-]{8})[A-Za-z0-9_\-]++"
            r"\.eyJ[A-Za-z0-9_\-]{8,}+\.[A-Za-z0-9_\-]{8}"
        ),
    ),
    ("aws-access-key", re.compile(r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])")),
    ("slack-token", re.compile(r"xox[abposr]-[0-9A-Za-z\-]{20,}")),
)

# No rule may start with an open-ended repeat: every search must stay linear in the length of the line (BL-25).
_KEYWORD = r"(?:password|passwd|passphrase|secret(?:[_\-]key)?|token|api[_\-]?key|access[_\-]?key)s?"
_SECRET_NAME = _KEYWORD + r"(?![A-Za-z0-9_\-])[\"']?"
QUOTED_ASSIGNMENT = re.compile(
    _SECRET_NAME
    + r"\s*(?::\s*[\w.\[\] |]{1,40}?=|:=|=>|:|=)\s*[bfr]?"  # the first form is a type annotation
    + r"(?:\"(?P<double>[^\"\n]{8,})\"|'(?P<single>[^'\n]{8,})')",
    re.I,
)
# Unquoted `name=value` or `name: value`, only in files where that is how values are written.
BARE_ASSIGNMENT = re.compile(_SECRET_NAME + r"\s*[:=]\s*(?P<value>(?![\"'`])\S{8,}+)", re.I)
DOCKER_ENV = re.compile(r"\s*(?:ENV|ARG)\s+\w*(?i:" + _KEYWORD + r")\s+(?![\"'])(?P<value>\S{8,}+)\s*$")
# Where prose or code surrounds the value, it has to look like one token.
PROSE_VALUE = re.compile(r"[A-Za-z0-9+/_\-.=~]{8,}+(?![^,;])")
BARE_SUFFIXES = {".env", ".yaml", ".yml", ".ini", ".toml", ".cfg", ".conf", ".properties", ".sh", ".ps1", ".md", ".txt"}
# In these files an unquoted value is the value, whatever characters it has.
CONFIG_SUFFIXES = {".env", ".yaml", ".yml", ".ini", ".toml", ".cfg", ".conf", ".properties"}
BEARER = re.compile(
    r"(?<![A-Za-z])(?P<header>authorization[\"']?\s*[:=,]\s*(?:[bfr]?[\"']\s*)?)?bearer\s+"
    r"(?P<value>[A-Za-z0-9._~+/=\-]{8,}+)",
    re.I,
)
URL_PASSWORD = re.compile(r"://[^\s/:@?#\"'`<>]{0,256}+:(?P<value>[^\s/?#\"'`<>]{1,256})@")
URL_PASSWORD_WORDS = {"pass", "password", "pwd"}  # how documents write the shape of such a URL

# A whole value that stands for a value: a variable reference, a template field, a mask.
PLACEHOLDER = re.compile(
    r"^\$\{\{|^\$\{\w+(?:[}:?\-]|$)|^\$\(|^\$(?:env:)?(?:[A-Z_][A-Z0-9_]*|[a-z_][a-z0-9_]*)$"
    r"|^<[^<>]*>?$|^\{\{|^\{.*\}$|^%\w+%$|^%\(\w+\)s$|^\*+$|^\*[a-z_]+$|^!(?:secret|env_var|include|vault)$"
    r"|^\.{3,}$|^https?://[^@]*$"
)
# Quote, plus, quote inside a quoted "value": it is two strings being joined, not one value.
JOINED_STRINGS = re.compile(r"[\"']\s{0,8}\+\s{0,8}[\"']")
PLACEHOLDER_WORD = re.compile(r"example|changeme|change[_\-]me|placeholder", re.I)
PLACEHOLDER_WORDS_ONLY = re.compile(r"[A-Za-z_\-. ]*")  # a value with a digit or other symbol is not a stand-in

EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}")
NO_REPLY = re.compile(r"^(?:no-?reply@.+|.+@users\.noreply\.github\.com)$", re.I)
# Domains reserved for documentation and tests (RFC 2606).
EXAMPLE_DOMAIN = re.compile(r"[@.](?:example\.(?:com|org|net)|example|test|invalid)$", re.I)
NOT_EMAIL = re.compile(r"^git@github\.com$|\.(?:png|jpe?g|svg|webp)$", re.I)  # SSH remote; icon@2x.png

_USER = r"[^\\/\s\"'`<>$%{}()\[\]*?|:,;]+"
PATH_RULES: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]+Users[\\/]+" + _USER, re.I),
    re.compile(r"(?<![A-Za-z0-9_.\-])(?:/mnt)?/[a-z]/Users/" + _USER, re.I),
    re.compile(r"(?<![A-Za-z0-9_.\-])/(?:home|Users)/" + _USER + r"(?=[/\s\"'`)\]:,;]|$)"),
    re.compile(r"(?<![A-Za-z0-9])[A-Za-z]--Users-[A-Za-z0-9]+"),  # a Windows path used as a folder name
)

# --- file name rules ---------------------------------------------------------------------------------------------

AUDIO_VIDEO = "wav mp3 ogg oga opus flac m4a aac amr wma weba webm mp4 mov 3gp avi mkv caf pcm aif aiff mid"
DOCUMENTS = "pdf doc docx xls xlsx ppt pptx odt ods odp rtf"
SUFFIX_RULES: dict[str, str] = {
    **dict.fromkeys([".db", ".db3", ".sqlite", ".sqlite3"], "database-file"),
    **dict.fromkeys([".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".ppk"], "key-file"),
    **dict.fromkeys(
        [f".{extension}" for extension in AUDIO_VIDEO.split()],
        "audio-or-video-file",
    ),
    **dict.fromkeys(
        [".jpg", ".jpeg", ".heic", ".heif", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".avif"], "photo-file"
    ),
    **dict.fromkeys([f".{extension}" for extension in DOCUMENTS.split()], "document-file"),
    ".log": "log-file",
    **dict.fromkeys([".npy", ".npz", ".pkl", ".pickle", ".emb"], "embedding-file"),
    **dict.fromkeys(
        [".onnx", ".pt", ".pth", ".ckpt", ".safetensors", ".gguf", ".tflite", ".h5", ".pb", ".bin"], "model-file"
    ),
    **dict.fromkeys([".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"], "archive-file"),
    **dict.fromkeys([".eml", ".mbox", ".ics"], "mail-or-calendar-file"),
}
# The only places a PNG may be. Anywhere else it may be a screenshot or a face.
ALLOWED_PNG = re.compile(
    r"docs/images/[^/]+\.png|personalities/[^/]+/avatar\.png|web/public/(?:icon|apple-touch-icon)(?:-\d{2,4})?\.png"
)
# What a file is, whatever it is called: matched against its first bytes.
MAGIC_RULES: tuple[tuple[str, re.Pattern[bytes]], ...] = tuple(
    (rule, re.compile(pattern, re.DOTALL))
    for rule, pattern in (
        ("image-file", rb"\x89PNG\r\n\x1a\n"),
        (
            "photo-file",
            rb"\xff\xd8\xff|GIF8[79]a|II\*\x00|MM\x00\*|RIFF.{4}WEBP|BM.{4}\x00{4}"
            rb"|.{4}ftyp(?:heic|heix|hevc|mif1|msf1|avif|avis)",
        ),
        (
            "audio-or-video-file",
            rb"RIFF.{4}(?:WAVE|AVI )|FORM.{4}AIF[FC]|OggS\x00|fLaC\x00"
            rb"|ID3[\x02-\x04]\x00|\xff[\xf1\xf2\xf3\xf9\xfa\xfb]"
            rb"|.{4}ftyp|\x1a\x45\xdf\xa3|#!AMR|caff\x00\x01|MThd\x00",
        ),
        ("document-file", rb"%PDF-|\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1|\{\\rtf"),
        (
            "archive-file",
            rb"PK(?:\x03\x04|\x05\x06)|\x1f\x8b\x08|7z\xbc\xaf\x27\x1c|Rar!\x1a\x07|\xfd7zXZ\x00"
            rb"|BZh[1-9]1AY&SY|\x28\xb5\x2f\xfd|.{257}ustar",
        ),
        ("embedding-file", rb"\x93NUMPY"),
    )
)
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
    if suffix == ".png" and not ALLOWED_PNG.fullmatch(path):
        yield "image-file"
    if suffix == ".png" and FACE_WORDS.search(path):
        yield "face-image-file"
    if "embedding" in name and suffix in (".json", ".csv", ".txt", ".dat"):
        yield "embedding-file"


def _email_allowed(address: str, in_content: bool) -> bool:
    if NO_REPLY.match(address):
        return True
    return in_content and bool(EXAMPLE_DOMAIN.search(address) or NOT_EMAIL.search(address))


def _is_placeholder(value: str) -> bool:
    if PLACEHOLDER.search(value):
        return True
    return bool(PLACEHOLDER_WORD.search(value) and PLACEHOLDER_WORDS_ONLY.fullmatch(value))


def _bare_values(line: str, config: bool) -> Iterator[str]:
    for match in BARE_ASSIGNMENT.finditer(line):
        value = match.group("value").rstrip(",;")
        name = line[match.start() : match.start("value")]
        # `NAME=value` is how an environment variable is written in any file.
        if config or (name.isupper() and name.endswith("=") and " " not in name):
            if len(value) >= 8:
                yield value
        # Elsewhere it needs a letter and a digit, so that prose such as "token: required" passes.
        elif PROSE_VALUE.match(value) and re.search(r"\d", value) and re.search(r"[A-Za-z]", value):
            yield value
    if docker := DOCKER_ENV.match(line):
        yield docker.group("value")


def line_rules(line: str, bare: bool, config: bool = False) -> Iterator[str]:
    """Rules broken by one line of content. `bare` also reads unquoted assignments, `config` takes them as they are."""
    for rule, pattern in SECRET_RULES:
        if pattern.search(line):
            yield rule
    quoted = (m.group("double") or m.group("single") for m in QUOTED_ASSIGNMENT.finditer(line))
    # A space at either end means the "value" is the code between two strings.
    values = [value for value in quoted if value == value.strip() and not JOINED_STRINGS.search(value)]
    if bare:
        values += _bare_values(line, config)
    if any(not _is_placeholder(value) for value in values):
        yield "secret-assignment"
    for match in BEARER.finditer(line):
        value = match.group("value")
        # Without the header name it needs a digit or a symbol, so that "bearer authentication" passes.
        if (match.group("header") or re.search(r"[0-9+/=_~]", value)) and not _is_placeholder(value):
            yield "bearer-token"
            break
    for match in URL_PASSWORD.finditer(line):
        value = match.group("value")
        if value not in URL_PASSWORD_WORDS and not _is_placeholder(value):
            yield "url-password"
            break
    if any(not _email_allowed(m.group(), in_content=True) for m in EMAIL.finditer(line)):
        yield "email-address"
    if any(pattern.search(line) for pattern in PATH_RULES):
        yield "absolute-local-path"


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8", errors="replace")


def content_rules(data: bytes, bare: bool, config: bool = False) -> Iterator[tuple[int, str]]:
    texts = [_decode(data)]
    if b"\x00" in data:
        # UTF-16 or UTF-32 without a byte order mark: dropping the zero bytes leaves the ASCII text.
        texts.append(data.replace(b"\x00", b"").decode("utf-8", errors="replace"))
    for text in texts:
        for number, line in enumerate(text.split("\n"), start=1):
            for rule in line_rules(line.rstrip("\r"), bare, config):
                yield number, rule


def file_rules(path: str, data: bytes) -> Iterator[tuple[int | None, str]]:
    """Every (line, rule) a file version breaks. Line is None for rules about the file as a whole."""
    for rule in name_rules(path):
        yield None, rule
    if data.startswith(b"SQLite format 3\x00"):
        yield None, "database-file"
    kind = next((rule for rule, magic in MAGIC_RULES if magic.match(data)), None)
    if kind and not (kind == "image-file" and ALLOWED_PNG.fullmatch(path)):
        yield None, kind
    if len(data) > MAX_FILE_BYTES or (len(data) > MAX_BINARY_BYTES and b"\x00" in data[:8000]):
        yield None, "big-file"
    name = PurePosixPath(path).name.lower()
    suffix = PurePosixPath(name).suffix
    config = suffix in CONFIG_SUFFIXES or name.startswith((".env", "dockerfile"))
    yield from content_rules(data, config or suffix in BARE_SUFFIXES or not suffix, config)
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
    revisions = ["HEAD", "--branches", "--tags", "--glob=refs/notes"]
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

    def ref_names(self, everything: bool) -> None:
        """Branch and notes ref names are pushed too. Tag names are read with the tags."""
        kinds = ["refs/heads", "refs/notes", *(["refs/remotes"] if everything else [])]
        refs = git(self.repo, "for-each-ref", "--format=%(objectname) %(refname)", *kinds).decode(errors="replace")
        for line in refs.splitlines():
            sha, _, ref = line.partition(" ")
            name = ref.split("/", 2)[2]
            self.findings += [Finding(sha, "(ref name)", None, rule) for rule in line_rules(name, bare=False)]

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
        scanner.ref_names(everything)
    return scanner.findings, len(commits), len(scanner.seen)


def _printable(text: str, encoding: str | None) -> str:
    """A file name the console cannot show is escaped, so that the findings are still listed."""
    encoding = encoding or "utf-8"
    return text.encode(encoding, "backslashreplace").decode(encoding)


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
        print(_printable(str(finding), sys.stdout.encoding))
    verdict = f"FAILED: {len(findings)} finding(s)" if findings else "passed"
    print(f"secrets check {verdict} ({commits} commits, {files} file versions)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
