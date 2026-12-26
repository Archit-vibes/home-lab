"""Logging set-up: only `SafeLogger` may put text in the log (contracts section 5)."""

from __future__ import annotations

import logging
from typing import Any

APP_LOGGER = "jarvis"
THIRD_PARTY = ("aiosqlite", "apscheduler", "asyncio", "httpcore", "httpx", "uvicorn", "uvicorn.error", "websockets")

_installed = False


def _redact(record: logging.LogRecord) -> None:
    """Keep where a third-party line came from and drop what it says: messages can carry user text."""
    error_type = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else "none"
    record.msg = f"third_party logger={record.name} at={record.module}:{record.lineno} error_type={error_type}"
    record.args = ()
    record.exc_info = None
    record.exc_text = None
    record.stack_info = None


def configure_logging() -> None:
    """Safe to call more than once."""
    global _installed
    for name in THIRD_PARTY:
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").disabled = True
    if _installed:
        return
    _installed = True
    previous = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        if record.name != APP_LOGGER:
            _redact(record)
        return record

    logging.setLogRecordFactory(factory)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    app = logging.getLogger(APP_LOGGER)
    app.addHandler(handler)
    app.setLevel(logging.INFO)
