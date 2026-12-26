"""More config and origin values at and past their bounds (contracts section 2)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from core.config import DEFAULT_ORIGINS, Settings, load_settings


def load(tmp_path: Path, text: str = "", origin: str = "") -> Settings:
    path = tmp_path / "jarvis.yaml"
    path.write_text(text, encoding="utf-8")
    return load_settings({"JARVIS_CONFIG": str(path), "JARVIS_SITE_ORIGIN": origin})


@pytest.mark.parametrize(
    "text",
    [
        "pin: {min_digits: 6, max_attempts: 1, lock_minutes: 1}",
        "pin: {max_attempts: 10}",
        "match: {cutoff: 0, suggest_cutoff: 0, margin: 0}",
        "match: {cutoff: 100, suggest_cutoff: 100, margin: 100}",
        "voice_check: {cutoff: 1}",
        "face: {cutoff: 1.0}",
        "backup: {hour: 0}",
        "backup: {hour: 23}",
        "personalities: {name_similarity: 100}",
    ],
)
def test_values_on_the_bound_are_accepted(tmp_path: Path, text: str) -> None:
    load(tmp_path, text)


@pytest.mark.parametrize(
    "text",
    [
        "outbound_timeout_s: .nan",
        "outbound_timeout_s: true",
        "limits: {text_chars: 2000.0}",
        "limits: {text_chars: true}",
        "match: {cutoff: 85.5}",
        "match: {suggest_cutoff: 86}",
        "backup: {hour: -1}",
        "pin:",  # a section left empty is not its defaults
        "timezone: ''",
        "timezone: Asia",
        "timezone: ../etc",
        "timezone: 5",
    ],
)
def test_wrong_types_and_values_fail_at_start(tmp_path: Path, text: str) -> None:
    with pytest.raises((ValidationError, OSError)):
        load(tmp_path, text)


@pytest.mark.parametrize(
    "origin",
    ["http://host:65536", "http://host:-1", "http://host:abc", "http://[::1", "http://", "https://:443", "host:8000"],
)
def test_broken_origins_fail(tmp_path: Path, origin: str) -> None:
    with pytest.raises(ValueError):
        load(tmp_path, origin=origin)


def test_one_bad_origin_in_a_list_fails_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        load(tmp_path, origin="http://127.0.0.1:8000,*")


def test_only_commas_and_spaces_mean_the_defaults(tmp_path: Path) -> None:
    assert load(tmp_path, origin=" , ,").site_origins == DEFAULT_ORIGINS


def test_ipv6_origin_keeps_its_brackets(tmp_path: Path) -> None:
    assert load(tmp_path, origin="HTTP://[::1]:80/").site_origins == ("http://[::1]",)


@pytest.mark.parametrize("value", ["", None])
def test_an_empty_or_absent_secret_is_none(tmp_path: Path, value: str | None) -> None:
    env = {} if value is None else {"JARVIS_HA_TOKEN": value}
    assert load_settings(env).secret("JARVIS_HA_TOKEN") is None
