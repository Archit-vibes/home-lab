"""The PIN: hashed with scrypt, never stored or logged as typed (section 7)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from contextlib import closing
from pathlib import Path

from core.db import FILE_NAME
from core.db.migrate import CORE_MIGRATIONS, connect, migrate

PIN_KEY = "pin_hash"
MAX_DIGITS = 32
_N, _R, _P = 2**15, 8, 1
_MAXMEM = 64 * 1024 * 1024
_LENGTH = 32


def is_pin_shaped(pin: str) -> bool:
    """Digits only and not too long: anything else cannot be a PIN and is not counted as a try."""
    return pin.isascii() and pin.isdigit() and len(pin) <= MAX_DIGITS


def _scrypt(pin: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=n, r=r, p=p, maxmem=_MAXMEM, dklen=_LENGTH)


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${_scrypt(pin, salt, _N, _R, _P).hex()}"


def matches(pin: str, stored: str) -> bool:
    """Blocks for the time scrypt takes: call it off the event loop. A damaged value matches nothing."""
    try:
        name, n, r, p, salt, expected = stored.split("$")
        if name != "scrypt":
            return False
        found = _scrypt(pin, bytes.fromhex(salt), int(n), int(r), int(p))
        return hmac.compare_digest(found, bytes.fromhex(expected))
    except (ValueError, OverflowError, MemoryError):
        return False


def store(data_dir: Path, pin: str, min_digits: int) -> None:
    """Save a new PIN and end every session (D-046). Creates or migrates the database."""
    if not (is_pin_shaped(pin) and len(pin) >= min_digits):
        raise ValueError(f"The PIN must be {min_digits} to {MAX_DIGITS} digits.")
    hashed = hash_pin(pin)
    data_dir.mkdir(parents=True, exist_ok=True)
    with closing(connect(data_dir / FILE_NAME)) as db:
        migrate(db, "core", CORE_MIGRATIONS)
        db.execute("BEGIN IMMEDIATE")
        with db:  # commits, or rolls back on an error
            db.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (PIN_KEY, hashed),
            )
            db.execute("DELETE FROM sessions")
            db.execute("DELETE FROM settings WHERE key LIKE 'notice\\_key:%' ESCAPE '\\'")  # core/auth/notice_keys.py
            db.execute("DELETE FROM settings WHERE key IN ('pin_failed', 'pin_locked_until')")


def clear_locks(data_dir: Path) -> None:
    """Both attempt locks (D-009, D-012)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    with closing(connect(data_dir / FILE_NAME)) as db:
        migrate(db, "core", CORE_MIGRATIONS)
        db.execute(
            "DELETE FROM settings WHERE key IN ('pin_failed', 'pin_locked_until', 'face_failed', 'face_locked_until')"
        )
