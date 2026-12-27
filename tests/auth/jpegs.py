"""JPEGs made at test time: as a camera or browser writes them, and crafted to be slow to decode (BS-38)."""

from __future__ import annotations

import struct

import cv2
import numpy as np


def encode(width: int, height: int, options: list[int] | None = None, *, grey: bool = False) -> bytes:
    """A smooth picture with some noise, so every scan has something in it."""
    ramp = np.linspace(0, 200, width, dtype=np.float32)
    picture = ramp + np.random.default_rng(1).integers(0, 40, (height, width))
    if not grey:
        picture = np.dstack([picture, picture[::-1], picture[:, ::-1]])
    done, data = cv2.imencode(".jpg", picture.astype(np.uint8), options or [])
    assert done
    return data.tobytes()


def _segment(marker: int, content: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(content) + 2) + content


def phone_like(width: int, height: int, *, progressive: bool = False) -> bytes:
    """The metadata an iPhone file carries, then the second picture that MPF points to (depth or gain map)."""
    thumbnail = encode(160, 120)
    # EXIF: a TIFF header, a first directory with the orientation, a second with the embedded thumbnail.
    first = struct.pack(">HHHIHHI", 1, 0x0112, 3, 1, 1, 0, 26)
    second = struct.pack(">HHHIIHHIII", 2, 0x0201, 4, 1, 56, 0x0202, 4, 1, len(thumbnail), 0)
    exif = b"Exif\0\0MM\0*" + struct.pack(">I", 8) + first + second + thumbnail
    xmp = b"http://ns.adobe.com/xap/1.0/\0<x:xmpmeta>" + b" " * 4000 + b"</x:xmpmeta>"
    metadata = [_segment(0xE1, exif), _segment(0xE1, xmp)]
    metadata += [_segment(0xE2, b"ICC_PROFILE\0" + bytes([part, 8]) + bytes(60_000)) for part in range(1, 9)]
    metadata += [_segment(0xE2, b"MPF\0MM\0*" + bytes(80)), _segment(0xFE, b"made for a test")]
    options = [cv2.IMWRITE_JPEG_PROGRESSIVE, 1] if progressive else []
    main = encode(width, height, [*options, cv2.IMWRITE_JPEG_QUALITY, 80])
    return main[:2] + b"".join(metadata) + main[2:] + encode(width // 4, height // 4)


def many_scans(count: int, width: int = 4000, height: int = 3000) -> bytes:
    """A flat grey progressive picture with its last, tiny scan repeated until it has `count` scans."""
    done, encoded = cv2.imencode(".jpg", np.full((height, width), 128, np.uint8), [cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
    assert done
    data = encoded.tobytes()
    scan = data[data.rindex(b"\xff\xda") : -2]
    return data[:-2] + scan * (count - data.count(b"\xff\xda")) + b"\xff\xd9"
