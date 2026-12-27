"""The page's recorder against the server: its own tests and the server's each use values they chose."""

from __future__ import annotations

import re

from core import audio
from core.config import ROOT
from core.ws import MAX_FRAME_BYTES

RECORDER = (ROOT / "web" / "src" / "audio" / "recorder.ts").read_text(encoding="utf-8")


def test_every_format_the_page_may_record_is_accepted_by_the_server() -> None:
    listed = re.search(r"const TYPES = \[([^\]]*)\]", RECORDER)
    assert listed
    types = re.findall(r'"([^"]+)"', listed[1])
    assert types
    assert [mime for mime in types if audio.container(mime) is None] == []


def test_the_pages_largest_part_fits_in_one_message() -> None:
    found = re.search(r"MAX_PART_BYTES = (\d+) \* (\d+);", RECORDER)
    assert found
    assert int(found[1]) * int(found[2]) < MAX_FRAME_BYTES
