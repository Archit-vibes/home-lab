"""Read an image's size from its header, before anything decodes it (contracts section 9). JPEG only."""

from __future__ import annotations

MAX_PIXELS = 12_000_000
# Start-of-frame markers: C0-CF without the Huffman (C4), reserved (C8) and arithmetic (CC) tables.
_FRAME_MARKERS = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
_BARE_MARKERS = frozenset({0x01, *range(0xD0, 0xD9)})  # no length follows
_END_OR_SCAN = frozenset({0x00, 0xD9, 0xDA})


class ImageError(Exception):
    """The bytes are not a JPEG that may be decoded."""


def jpeg_size(data: bytes, max_pixels: int = MAX_PIXELS) -> tuple[int, int]:
    """Width and height. Call it before decoding: raises for other formats and for too many pixels.

    Another format is refused because a decoder goes by the bytes, not by the request's content type.
    """
    if not data.startswith(b"\xff\xd8"):
        raise ImageError("not a JPEG")
    at = 2
    while at + 1 < len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        if marker == 0xFF:  # a fill byte
            at += 1
            continue
        at += 2
        if marker in _BARE_MARKERS:
            continue
        length = int.from_bytes(data[at : at + 2])
        if marker in _END_OR_SCAN or length < 2:
            break
        if marker in _FRAME_MARKERS:
            if at + 7 > len(data):
                break
            height = int.from_bytes(data[at + 3 : at + 5])
            width = int.from_bytes(data[at + 5 : at + 7])
            if not 0 < width * height <= max_pixels:
                raise ImageError("the image has no size or too many pixels")
            return width, height
        at += length
    raise ImageError("the image header cannot be read")
