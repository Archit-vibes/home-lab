"""Check a photo's JPEG structure and size before anything decodes it (contracts section 9). JPEG only.

A few bytes can ask a decoder for minutes of work, so the whole file is walked marker by marker, the way libjpeg
reads it, without decoding anything. What a camera or a browser does not write is refused (BS-38).
"""

from __future__ import annotations

import re

MAX_PIXELS = 12_000_000
# A decoder goes over the whole picture once per scan. Cameras write 1 (baseline) or about 10 (progressive).
MAX_SCANS = 20
# Segments in one image, scans and metadata together. It keeps the walk short, and a decoder that stores metadata from
# piling it up. A camera photo with EXIF, XMP, a colour profile in pieces and progressive tables has well under 100.
MAX_MARKERS = 200
_FRAMES = frozenset({0xC0, 0xC1, 0xC2})  # baseline, extended and progressive, all Huffman coded
_SCAN, _END, _TEM = 0xDA, 0xD9, 0x01
# Huffman tables, scan, quantisation tables, line count, restart interval, APP0-15 and comment.
_SEGMENTS = frozenset({0xC4, _SCAN, 0xDB, 0xDC, 0xDD, *range(0xE0, 0xF0), 0xFE})
# The next marker: not a stuffed byte (00) or a restart (D0-D7) of scan data, and not a fill byte (FF).
_NEXT_MARKER = re.compile(rb"\xff([^\x00\xd0-\xd7\xff])")


class ImageError(Exception):
    """The bytes are not a JPEG that may be decoded."""


def jpeg_size(data: bytes, max_pixels: int = MAX_PIXELS) -> tuple[int, int]:
    """Width and height of the first image. Call it before decoding: raises for whatever may not be decoded.

    That is another format (a decoder goes by the bytes, not by the request's content type), too many pixels, scans or
    segments, a second frame, and coding that cameras do not use. What follows the end of the first image, such as the
    further pictures of an iPhone file, is never decoded and not looked at.
    """
    if not data.startswith(b"\xff\xd8"):
        raise ImageError("not a JPEG")
    size: tuple[int, int] | None = None
    at, scans = 2, 0
    for _ in range(MAX_MARKERS):
        found = _NEXT_MARKER.search(data, at)
        if found is None:
            break
        if size is None and data[at : found.start()].strip(b"\xff"):
            break  # before the frame, only fill bytes may stand between segments
        marker, at = data[found.start() + 1], found.end()
        if marker == _END:
            break
        if marker == _TEM:  # no length follows
            continue
        if marker not in _SEGMENTS and marker not in _FRAMES:
            raise ImageError("the image is coded in a way that is not accepted")
        length = int.from_bytes(data[at : at + 2])
        if length < 2 or at + length > len(data):
            # Never accept here: a decoder carries on past a length it cannot use, into what was not looked at.
            raise ImageError("the image has a segment with a broken length")
        if marker in _FRAMES:
            if size is not None or length < 8:
                raise ImageError("the image has more than one frame, or a broken one")
            size = _frame_size(data[at + 2 : at + 8], max_pixels)
        elif marker == _SCAN:
            scans += 1
            if size is None or scans > MAX_SCANS:
                raise ImageError("the image has too many scans, or one without a frame")
        at += length
    else:
        raise ImageError("the image has too many segments")
    if size is None:
        raise ImageError("the image header cannot be read")
    return size


def _frame_size(frame: bytes, max_pixels: int) -> tuple[int, int]:
    """From the six bytes: bits per sample, height, width, number of colour components."""
    precision, components = frame[0], frame[5]
    height, width = int.from_bytes(frame[1:3]), int.from_bytes(frame[3:5])
    if precision != 8 or components > 3:
        raise ImageError("the image is not an 8-bit grey or colour photo")
    if not 0 < width * height <= max_pixels:
        raise ImageError("the image has no size or too many pixels")
    return width, height
