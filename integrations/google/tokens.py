"""The token file `<data_dir>/google_token.json`: mode 0600, never in the database or a backup."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

FILE_NAME = "google_token.json"
EARLY = timedelta(seconds=60)  # refresh a token that is about to expire


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_at: str  # ISO 8601 with offset

    def expired(self, now: datetime) -> bool:
        return now >= datetime.fromisoformat(self.expires_at) - EARLY


def expiry(now: datetime, expires_in: int) -> str:
    return (now + timedelta(seconds=expires_in)).isoformat(timespec="seconds")


def load(data_dir: Path) -> Tokens | None:
    """None when there is no file or it cannot be used: either way the answer is to sign in."""
    try:
        data = json.loads((data_dir / FILE_NAME).read_text(encoding="utf-8"))
        tokens = Tokens(data["access_token"], data["refresh_token"], data["expires_at"])
        if not all(isinstance(value, str) and value for value in asdict(tokens).values()):
            return None
        if datetime.fromisoformat(tokens.expires_at).tzinfo is None:
            return None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return tokens


def save(data_dir: Path, tokens: Tokens) -> None:
    """Replace the file in one step. The new one is private from the start (`mkstemp` makes it 0600)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=data_dir, prefix=".google-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(asdict(tokens), file)
        os.replace(temporary, data_dir / FILE_NAME)
    finally:
        Path(temporary).unlink(missing_ok=True)
