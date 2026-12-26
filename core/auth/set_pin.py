"""`python -m core.auth.set_pin`: typed twice at a prompt (or two lines on stdin). No argument carries the PIN."""

from __future__ import annotations

import getpass
import sys

from core.auth import pin
from core.config import load_settings


def _ask(prompt: str) -> str:
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return sys.stdin.readline().rstrip("\r\n")


def main() -> int:
    if sys.argv[1:]:
        print("Give no arguments: the PIN is typed at the prompt.", file=sys.stderr)
        return 2
    settings = load_settings()
    first, second = _ask("New PIN: "), _ask("Repeat it: ")
    if first != second:
        print("The two did not match. Nothing was changed.", file=sys.stderr)
        return 1
    try:
        pin.store(settings.data_dir, first, settings.config.pin.min_digits)
    except ValueError as exc:
        print(f"{exc} Nothing was changed.", file=sys.stderr)
        return 1
    print("PIN saved. Every device has been signed out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
