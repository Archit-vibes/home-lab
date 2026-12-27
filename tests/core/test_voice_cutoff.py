"""The provisional voice check cutoff (TF-10, D-066). The scores are of SYNTHETIC Piper voices."""

from __future__ import annotations

from core.config import Config, load_settings

HIGHEST_OTHER_VOICE = 0.802  # measured over seven voices: 0.75 let 31 of their clips through


def test_the_shipped_cutoff_refuses_the_closest_other_voice() -> None:
    assert load_settings().config.voice_check.cutoff == Config().voice_check.cutoff > HIGHEST_OTHER_VOICE
