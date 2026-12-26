"""`python -m core.auth.clear_lock`: lets the PIN and face be tried again (D-009, D-012)."""

from __future__ import annotations

import sys

from core.auth import pin
from core.config import load_settings


def main() -> int:
    pin.clear_locks(load_settings().data_dir)
    print("Both locks are cleared.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
