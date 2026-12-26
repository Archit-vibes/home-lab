"""Cancelled transactions, oversized audio and images, and Python's own error output (BL-39, BS-04, BS-28)."""

import asyncio
import io
import sqlite3
import struct
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import closing
from pathlib import Path
from typing import Any

import av
import numpy as np
import pytest

from core.audio import AudioError, TooLong, decode
from core.config import ROOT
from core.db import Database
from core.images import MAX_PIXELS, ImageError, jpeg_size


@pytest.fixture
async def db(tmp_path: Path) -> AsyncIterator[Database]:
    database = await Database.open(tmp_path / "x.db")
    await database.execute("CREATE TABLE t (a TEXT)")
    yield database
    await database.close()


def stored(tmp_path: Path) -> list[str]:
    """As another program, or the app after a crash, would read it."""
    with closing(sqlite3.connect(tmp_path / "x.db")) as other:
        return [a for (a,) in other.execute("SELECT a FROM t")]


async def still_works(db: Database, tmp_path: Path, expected: list[str]) -> None:
    await db.execute("INSERT INTO t VALUES ('after')")
    async with db.transaction() as tx:
        await tx.execute("INSERT INTO t VALUES ('later')")
    assert stored(tmp_path) == [*expected, "after", "later"]


async def test_cancelled_as_it_begins(db: Database, tmp_path: Path) -> None:
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0), db.transaction():
            pass
    await still_works(db, tmp_path, [])


@pytest.mark.parametrize(("statement", "expected"), [("BEGIN IMMEDIATE", []), ("COMMIT", ["x"])])
async def test_cancelled_while_a_statement_runs(
    db: Database, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statement: str, expected: list[str]
) -> None:
    connection = db._connection
    execute = connection.execute

    def cancelling(sql: str, *args: Any) -> Any:
        if sql == statement:
            task = asyncio.current_task()
            assert task is not None
            task.cancel()
        return execute(sql, *args)

    async def write() -> None:
        async with db.transaction() as tx:
            await tx.execute("INSERT INTO t VALUES ('x')")

    monkeypatch.setattr(connection, "execute", cancelling)
    with pytest.raises(asyncio.CancelledError):
        await asyncio.create_task(write())
    monkeypatch.undo()
    await still_works(db, tmp_path, expected)


async def test_a_commit_that_fails_is_rolled_back(db: Database, tmp_path: Path) -> None:
    await db.execute("CREATE TABLE p (id INTEGER PRIMARY KEY)")
    await db.execute("CREATE TABLE c (p REFERENCES p DEFERRABLE INITIALLY DEFERRED)")
    with pytest.raises(sqlite3.IntegrityError):
        async with db.transaction() as tx:
            await tx.execute("INSERT INTO c VALUES (1)")
    await still_works(db, tmp_path, [])


def flac(rate: int, block: int, frames: int = 1) -> bytes:
    buffer = io.BytesIO()
    with av.open(buffer, mode="w", format="mp4", options={"strict": "experimental"}) as output:
        stream = output.add_stream("flac", rate=rate, options={"frame_size": str(block)})
        for index in range(frames):
            samples = np.zeros((1, block), dtype=np.int16)
            frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
            frame.sample_rate = rate
            frame.pts = index * block
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode(None):
            output.mux(packet)
    return buffer.getvalue()


class Spy:
    """Stands in for the resampler and records how many seconds of audio it was given."""

    seconds = 0.0

    def __init__(self, **kwargs: Any) -> None:
        self._real = REAL_RESAMPLER(**kwargs)

    def resample(self, frame: av.AudioFrame | None) -> list[av.AudioFrame]:
        if frame is not None:
            Spy.seconds += frame.samples / frame.sample_rate
        return self._real.resample(frame)


REAL_RESAMPLER = av.AudioResampler


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> type[Spy]:
    Spy.seconds = 0.0
    monkeypatch.setattr(av, "AudioResampler", Spy)
    return Spy


# 16 samples a block: even unfixed, 1 Hz is only 256,000 output samples.
@pytest.mark.parametrize("rate", [1, 100, 7_999, 384_000])
def test_an_odd_sample_rate_is_refused_before_resampling(spy: type[Spy], rate: int) -> None:
    with pytest.raises(AudioError, match="sample rate"):
        decode(flac(rate, 16), "audio/mp4")
    assert spy.seconds == 0


def test_the_length_is_tested_before_resampling(spy: type[Spy]) -> None:
    with pytest.raises(TooLong):
        decode(flac(8_000, 16_384), "audio/mp4", max_seconds=1)  # one frame of 2 seconds
    assert spy.seconds == 0


def test_an_ordinary_low_rate_still_decodes() -> None:
    assert abs(len(decode(flac(8_000, 4_096, 2), "audio/mp4", max_seconds=2)) - 16_384) < 200


def jpeg(width: int, height: int, marker: int = 0xC0, before: bytes = b"") -> bytes:
    """A header only: there are no pixels to decode."""
    frame = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + before + bytes([0xFF, marker]) + struct.pack(">H", len(frame) + 2) + frame


THUMBNAIL = b"\xff\xe1" + struct.pack(">H", 2 + len(jpeg(10, 10))) + jpeg(10, 10)


@pytest.mark.parametrize("marker", [0xC0, 0xC2])
def test_the_size_comes_from_the_header(marker: int) -> None:
    assert jpeg_size(jpeg(4000, 3000, marker)) == (4000, 3000)
    assert jpeg_size(jpeg(640, 480, marker, before=THUMBNAIL + b"\xff")) == (640, 480)


@pytest.mark.parametrize(
    "data",
    [
        jpeg(4001, 3000),
        jpeg(65_535, 65_535, 0xC2),
        jpeg(65_535, 65_535, before=THUMBNAIL),
        jpeg(0, 10),
        jpeg(10, 0),
        b"",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 40,
        b"\xff\xd8",
        b"\xff\xd8\xff\xda\x00\x02",
        b"\xff\xd8junk" + jpeg(10, 10)[2:],
        jpeg(10, 10)[:8],
        b"\xff\xd8\xff\xe0\x00\x00" + jpeg(10, 10)[2:],
    ],
)
def test_a_too_large_or_unreadable_image_is_refused(data: bytes) -> None:
    assert MAX_PIXELS == 12_000_000
    with pytest.raises(ImageError):
        jpeg_size(data)


SCRIPT = """
import gc, threading, warnings
from core.logs import configure_logging

configure_logging()
configure_logging()

def fail():
    raise ValueError("thread-words")

class Bad:
    def __del__(self):
        raise ValueError("unraisable-words")

warnings.warn("warning-words")
thread = threading.Thread(target=fail, name="name-words")
thread.start()
thread.join()
Bad()
gc.collect()
"""


def test_warnings_and_stray_exceptions_log_no_message() -> None:
    run = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=60)
    output = run.stdout + run.stderr
    assert run.returncode == 0
    assert "-words" not in output
    for line in (
        "python_warning category=UserWarning",
        "thread_failed error_type=ValueError",
        "unraisable_error error_type=ValueError",
    ):
        assert line in output
