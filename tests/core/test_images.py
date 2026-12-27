"""Which JPEGs may be decoded (BS-38). Every picture is made here; no photo is committed."""

from __future__ import annotations

import struct
import time

import cv2
import numpy as np
import pytest

from core.images import MAX_MARKERS, MAX_SCANS, ImageError, jpeg_size
from tests.auth import jpegs


def decodes(data: bytes, size: tuple[int, int]) -> None:
    assert jpeg_size(data) == size
    picture = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert picture is not None
    assert sorted(picture.shape[:2]) == sorted(size)


@pytest.mark.parametrize(
    "options",
    [
        [],
        [cv2.IMWRITE_JPEG_PROGRESSIVE, 1],
        [cv2.IMWRITE_JPEG_PROGRESSIVE, 1, cv2.IMWRITE_JPEG_RST_INTERVAL, 4],
        [cv2.IMWRITE_JPEG_RST_INTERVAL, 1, cv2.IMWRITE_JPEG_OPTIMIZE, 1],
        [cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444],
    ],
    ids=["baseline", "progressive", "progressive with restarts", "restarts", "4:4:4"],
)
def test_what_an_encoder_writes_passes(options: list[int]) -> None:
    decodes(jpegs.encode(640, 480, options), (640, 480))
    decodes(jpegs.encode(64, 48, options, grey=True), (64, 48))


@pytest.mark.parametrize("progressive", [False, True], ids=["baseline", "progressive"])
def test_a_phone_like_file_passes(progressive: bool) -> None:
    """EXIF with a thumbnail, XMP, a colour profile in pieces, MPF and a second picture after the end."""
    data = jpegs.phone_like(4000, 3000, progressive=progressive)
    decodes(data, (4000, 3000))
    decodes(data + b"\xff\xd8 not a picture at all" + bytes(1000), (4000, 3000))


def test_a_file_cut_short_still_passes() -> None:
    data = jpegs.encode(640, 480)
    assert jpeg_size(data[:-500]) == (640, 480)


@pytest.mark.parametrize("scans", [MAX_SCANS + 1, 75_000])
def test_many_scans_are_refused(scans: int) -> None:
    data = jpegs.many_scans(scans)
    started = time.perf_counter()
    with pytest.raises(ImageError, match="scans"):
        jpeg_size(data)
    assert time.perf_counter() - started < 0.5


def test_as_many_scans_as_allowed_pass() -> None:
    assert jpeg_size(jpegs.many_scans(MAX_SCANS)) == (4000, 3000)


def inserted(data: bytes, extra: bytes, *, before: bytes = b"\xff\xda") -> bytes:
    at = data.index(before)
    return data[:at] + extra + data[at:]


FRAME = struct.pack(">BHHB", 8, 48, 64, 1) + b"\x01\x11\x00"


@pytest.mark.parametrize("marker", [0xE1, 0xE2, 0xED, 0xFE, 0xDB, 0xC4, 0x01])
def test_very_many_segments_are_refused(marker: int) -> None:
    """A decoder that stores metadata would pile them up."""
    one = bytes([0xFF, marker]) + (b"" if marker == 0x01 else b"\x00\x02")
    with pytest.raises(ImageError, match="segments"):
        jpeg_size(inserted(jpegs.encode(64, 48), one * MAX_MARKERS))


@pytest.mark.parametrize("filler", [b"\xff", b"\xff\xd0", b"\xff\x00"], ids=["fill", "restart", "stuffed"])
def test_two_megabytes_of_filler_is_walked_quickly(filler: bytes) -> None:
    data = jpegs.encode(64, 48)[:-2] + filler * (2_000_000 // len(filler))
    started = time.perf_counter()
    assert jpeg_size(data) == (64, 48)
    assert time.perf_counter() - started < 0.5


@pytest.mark.parametrize(
    "marker", [0xC3, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF, 0xCC, 0xD8, 0xDE, 0xDF, 0x02, 0xF0]
)
def test_coding_that_cameras_do_not_use_is_refused(marker: int) -> None:
    """Arithmetic, lossless and hierarchical JPEG, a second start and reserved markers."""
    segment = bytes([0xFF, marker]) + struct.pack(">H", len(FRAME) + 2) + FRAME
    with pytest.raises(ImageError):
        jpeg_size(b"\xff\xd8" + segment)
    with pytest.raises(ImageError):
        jpeg_size(inserted(jpegs.encode(64, 48), segment))


@pytest.mark.parametrize("where", [b"\xff\xda", b"\xff\xd9"], ids=["before the scan", "after the scan"])
def test_a_second_frame_is_refused(where: bytes) -> None:
    second = b"\xff\xc0" + struct.pack(">H", len(FRAME) + 2) + FRAME
    with pytest.raises(ImageError, match="frame"):
        jpeg_size(inserted(jpegs.encode(64, 48), second, before=where))


@pytest.mark.parametrize(("precision", "components"), [(12, 1), (16, 1), (8, 4), (8, 10)])
def test_only_8_bit_grey_or_colour_passes(precision: int, components: int) -> None:
    frame = struct.pack(">BHHB", precision, 48, 64, components) + b"\x01\x11\x00" * components
    with pytest.raises(ImageError, match="8-bit"):
        jpeg_size(b"\xff\xd8\xff\xc0" + struct.pack(">H", len(frame) + 2) + frame)


def test_a_scan_hidden_behind_stray_bytes_is_counted() -> None:
    """libjpeg searches on for the next marker, so the walk does too."""
    data = jpegs.many_scans(MAX_SCANS).replace(b"\xff\xda", b"stray\xff\x00\xff\xff\xda")
    assert jpeg_size(data) == (4000, 3000)
    more = data[:-2] + b"stray" + data[data.rindex(b"\xff\xda") :]
    with pytest.raises(ImageError, match="scans"):
        jpeg_size(more)


def test_the_slowest_photo_that_passes_decodes_in_seconds() -> None:
    """The bound that the limits give: 12 megapixels in colour, gone over `MAX_SCANS` times."""
    ramp = np.linspace(0, 255, 4000, dtype=np.float32).astype(np.uint8)
    picture = cv2.cvtColor(np.tile(ramp, (3000, 1)), cv2.COLOR_GRAY2BGR)
    done, encoded = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
    assert done
    data = encoded.tobytes()
    first = data.index(b"\xff\xda")  # the first scan covers all three colours
    scan = data[first : data.index(b"\xff\xc4", first)]
    data = data[:-2] + scan * (MAX_SCANS - data.count(b"\xff\xda")) + data[-2:]
    assert len(data) <= 2_097_152
    started = time.perf_counter()
    decodes(data, (4000, 3000))
    assert time.perf_counter() - started < 10
