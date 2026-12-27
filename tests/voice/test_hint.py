"""The hint that spells the personalities' names for speech to text (AC-17). `models` tests hear it for real."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.config import SttConfig
from core.voice.stt import FasterWhisper, sentence

from . import test_adapters
from .test_adapters import SILENCE, Whisper, files

whisper = test_adapters.whisper  # the fixture


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["Jarvis"], "Jarvis is a name."),
        (["Jarvis", "Yuki"], "Jarvis and Yuki are names."),
        (["Friday", "Nova", "Max", "Mr. Echo"], "Friday, Nova, Max and Mr. Echo are names."),
    ],
)
def test_the_hint_is_a_sentence_that_ends_in_no_name(names: list[str], expected: str) -> None:
    assert sentence(names) == expected


def hotwords(tmp_path: Path, whisper: type[Whisper], names: list[str]) -> str | None:
    files(tmp_path)
    FasterWhisper(tmp_path, SttConfig()).transcribe(SILENCE, names)
    asked: str | None = whisper.asked[-1]["hotwords"]
    return asked


def test_every_name_is_hinted_once(tmp_path: Path, whisper: type[Whisper]) -> None:
    assert hotwords(tmp_path, whisper, ["Nova", "Max", "Nova"]) == "Nova and Max are names."


def test_too_many_names_lose_the_last_ones_and_keep_the_sentence(
    tmp_path: Path,
    whisper: type[Whisper],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(whisper, "max_length", 16)  # room for 7 tokens: the fake counts words
    assert hotwords(tmp_path, whisper, [f"N{i}" for i in range(9)]) == "N0, N1, N2 and N3 are names."


def test_a_hint_with_no_room_at_all_is_left_out(
    tmp_path: Path,
    whisper: type[Whisper],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(whisper, "max_length", 4)
    assert hotwords(tmp_path, whisper, ["Jarvis"]) is None
