"""The token files `<data_dir>/google_token*.json`, one per account: mode 0600, never in the database or a backup."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

FILE_NAME = "google_token.json"
EARLY = timedelta(seconds=60)  # refresh a token that is about to expire


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_at: str  # ISO 8601 with offset
    client_id: str = ""  # the client it was signed in with; empty in a file made before accounts
    email: str = ""  # whose it is, so that one Google account is not signed in under two names

    def expired(self, now: datetime) -> bool:
        return now >= datetime.fromisoformat(self.expires_at) - EARLY


def expiry(now: datetime, expires_in: int) -> str:
    return (now + timedelta(seconds=expires_in)).isoformat(timespec="seconds")


def read(data_dir: Path, name: str) -> dict[str, Any]:
    """A private file's object, or empty when it cannot be used."""
    try:
        data = json.loads((data_dir / name).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def load(data_dir: Path, name: str = FILE_NAME) -> Tokens | None:
    """None when there is no file or it cannot be used: either way the answer is to sign in."""
    try:
        data = read(data_dir, name)
        more = {key: data.get(key, "") for key in ("client_id", "email")}
        tokens = Tokens(data["access_token"], data["refresh_token"], data["expires_at"], **more)
        if not all(isinstance(value, str) for value in asdict(tokens).values()):
            return None
        if not (tokens.access_token and tokens.refresh_token and tokens.expires_at):
            return None
        if datetime.fromisoformat(tokens.expires_at).tzinfo is None:
            return None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return tokens


def write(data_dir: Path, name: str, data: dict[str, str]) -> None:
    """Replace a private file in one step. The new one is private from the start (`mkstemp` makes it 0600)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=data_dir, prefix=".google-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(data, file)
        os.replace(temporary, data_dir / name)
    finally:
        Path(temporary).unlink(missing_ok=True)


def save(data_dir: Path, tokens: Tokens, name: str = FILE_NAME) -> None:
    write(data_dir, name, {key: value for key, value in asdict(tokens).items() if value})
