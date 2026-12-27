"""The voice check cutoff that ships, chosen by Archit from their own voice (D-074)."""

from __future__ import annotations

from core.config import Config, load_settings

LOWEST_OWN_SCORE = 0.691  # over 26 of the owner's spoken commands; 0.81 refused most of them


def test_the_shipped_cutoff_accepts_the_owner_with_some_room() -> None:
    cutoff = load_settings().config.voice_check.cutoff
    assert cutoff == Config().voice_check.cutoff
    assert 0.6 <= cutoff <= LOWEST_OWN_SCORE - 0.02
