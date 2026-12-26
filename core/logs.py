"""Logging set-up: only `SafeLogger` may put text in the log (contracts section 5)."""

from __future__ import annotations

import logging
import sys
import threading
import traceback
import warnings
from pathlib import Path
from types import TracebackType
from typing import Any, TextIO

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


def frames(tb: TracebackType | None) -> str:
    """`file:line` of each frame, with no source text or message."""
    return ",".join(f"{'/'.join(Path(frame.filename).parts[-3:])}:{frame.lineno}" for frame in traceback.extract_tb(tb))


def _warning(
    message: Warning | str,
    category: type[Warning],
    filename: str,
    lineno: int,
    file: TextIO | None = None,
    line: str | None = None,
) -> None:
    where = "/".join(Path(filename).parts[-3:])
    logging.getLogger(APP_LOGGER).warning("python_warning category=%s at=%s:%s", category.__name__, where, lineno)


def _stray(event: str, error_type: type[BaseException], tb: TracebackType | None) -> None:
    logging.getLogger(APP_LOGGER).error("%s error_type=%s at=%s", event, error_type.__name__, frames(tb))


def _thread_failed(args: threading.ExceptHookArgs) -> None:
    if args.exc_type is not SystemExit:  # ignored by Python too
        _stray("thread_failed", args.exc_type, args.exc_traceback)


def _unraisable(unraisable: sys.UnraisableHookArgs) -> None:
    _stray("unraisable_error", unraisable.exc_type, unraisable.exc_traceback)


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
    # Python's own reports print the message, which can hold user words.
    warnings.showwarning = _warning
    threading.excepthook = _thread_failed
    sys.unraisablehook = _unraisable
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    app = logging.getLogger(APP_LOGGER)
    app.addHandler(handler)
    app.setLevel(logging.INFO)
