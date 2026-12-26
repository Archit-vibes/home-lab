"""What a skill handler is given (contracts section 5)."""

from __future__ import annotations

import asyncio
import logging
import re
import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import httpx

from core.logs import APP_LOGGER

if TYPE_CHECKING:
    from core.config import Settings
    from core.db import Database
    from core.personalities import Personality

_TEXT_KEYS = frozenset({"skill", "action", "folder", "personality", "status", "code", "error_type"})
_SAFE_TEXT = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}")


def iso_utc(moment: datetime) -> str:
    """UTC ISO 8601 ending in `Z`, the form stored and sent."""
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class Clock:
    def __init__(self, timezone: str) -> None:
        self.zone = ZoneInfo(timezone)

    def utcnow(self) -> datetime:
        return datetime.now(UTC)

    def now(self) -> datetime:
        return self.utcnow().astimezone(self.zone)


class ServiceError(Exception):
    """An outside service did not answer."""


class ServiceTimeout(ServiceError):
    pass


class ServiceOffline(ServiceError):
    pass


class HttpClient:
    """One shared client: no redirects, no retries, and a limit on the whole call."""

    def __init__(self, timeout_s: float, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._timeout_s = timeout_s
        self._client = httpx.AsyncClient(follow_redirects=False, timeout=timeout_s, transport=transport)

    async def request(self, method: str, url: str, **httpx_kwargs: Any) -> httpx.Response:
        try:
            async with asyncio.timeout(self._timeout_s):
                return await self._client.request(method, url, **httpx_kwargs)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ServiceTimeout("the service took too long") from exc
        except httpx.TransportError as exc:
            raise ServiceOffline("the service could not be reached") from exc

    async def close(self) -> None:
        await self._client.aclose()


def _field(key: str, value: object) -> str:
    if value is None or isinstance(value, bool | int | float):
        return f"{key}={value}"
    if key in _TEXT_KEYS and isinstance(value, str) and _SAFE_TEXT.fullmatch(value):
        return f"{key}={value}"
    return f"{key}=<redacted>"


class SafeLogger:
    """One line per call. `event` is a constant in code; other text is written only for a few known keys."""

    def __init__(self) -> None:
        self._log = logging.getLogger(APP_LOGGER)

    def _write(self, level: int, event: str, fields: Mapping[str, object]) -> None:
        self._log.log(level, "%s", " ".join([event, *(_field(k, v) for k, v in fields.items())]))

    def info(self, event: str, **fields: object) -> None:
        self._write(logging.INFO, event, fields)

    def warning(self, event: str, **fields: object) -> None:
        self._write(logging.WARNING, event, fields)

    def error(self, event: str, **fields: object) -> None:
        self._write(logging.ERROR, event, fields)

    def exception(self, event: str, exc: BaseException, **fields: object) -> None:
        """The type and `file:line` frames of `exc`, never its message."""
        frames = ",".join(
            f"{'/'.join(Path(frame.filename).parts[-3:])}:{frame.lineno}"
            for frame in traceback.extract_tb(exc.__traceback__)
        )
        line = " ".join([event, *(_field(k, v) for k, v in fields.items())])
        self._log.error("%s error_type=%s at=%s", line, type(exc).__name__, frames)


@dataclass(frozen=True)
class Context:
    db: Database
    config: Mapping[str, Any]  # this skill's section of `skills`
    settings: Settings
    clock: Clock
    http: HttpClient
    log: SafeLogger
    personality: Personality  # the one answering
