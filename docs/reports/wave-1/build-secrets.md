# Build: secrets check (BL-24, BL-25, BL-26, BL-27, BS-20)

Branch: worktree-agent-a93eb8196a4a7cc35, code commit 129dfe2.
Files: scripts/check_secrets.py, tests/scripts/test_check_secrets.py, this report.

## Result
- BL-24: quoted passphrases, symbol and letter-only config values, Bearer headers, URL passwords, Dockerfile ENV,
  values starting with $ or containing "example", SECRET_KEY names are found.
- BL-25: every rule is linear per line; a timed test covers about 100,000-character lines.
- BL-26: branch and notes ref names, git notes (with removed ones) and UTF-16/32 without BOM are scanned.
- BL-27: unprintable file names are escaped.
- BS-20: media, documents and archives are refused by first bytes; .pdf, office files, .log by name;
  PNG only at docs/images/<file>.png and personalities/<id>/avatar.png. BL-24 to BL-27 and BS-20 can be retested.

## Commands
- ruff check . passed; ruff format --check scripts tests passed; mypy scripts tests/scripts passed.
- pytest tests/scripts: 169 passed, 0 failed (first runs had failures, fixed; one rule was quadratic on whitespace).
- check_secrets.py --all: passed, 37 commits, 259 file versions, all local branches (before this report's commit).

## Flags seen on the repo, both false positives, no real leak
- tests/core/test_http.py:12 (wave 1 branch): a made-up Host value at the reserved ".example" domain.
  Fix: .example, .test and .invalid addresses are allowed in content (never as commit email).
- tests/scripts/test_check_secrets.py, two older pushed commits: a split fake value in a test.
  Fix: a quoted "value" holding quote-plus-quote is treated as joined strings.

## Choices that limit the rules
- In .md, .txt, .sh, .ps1, files without suffix and messages, a lower-case unquoted value still needs a letter and a
  digit. Upper-case NAME=value is taken as it is.
- "Bearer x" without the word Authorization needs a digit or symbol.
- URL passwords that are literally pass, password or pwd are allowed (documentation shape).

## Not tested / not done
- Not run on Linux or in Docker; not run through scripts/check.py.
- Outside these rows, still open: git stash and custom refs (BS-21); PINs, phone numbers, tailnet names, %40 emails,
  c%3A paths (BS-23); "token_value=" and unquoted values in .py (BS-19).
- Media with no recognisable header (raw PCM under another name, MP3 starting mid-stream) passes; .ico is not checked.
