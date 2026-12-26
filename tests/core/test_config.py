from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from core.config import DEFAULT_ORIGINS, ROOT, Config, load_settings


def write(tmp_path: Path, text: str) -> dict[str, str]:
    path = tmp_path / "jarvis.yaml"
    path.write_text(text, encoding="utf-8")
    return {"JARVIS_CONFIG": str(path)}


def test_shipped_file_lists_every_key_with_its_default() -> None:
    shipped = yaml.safe_load((ROOT / "config" / "jarvis.yaml").read_text(encoding="utf-8"))
    skills = shipped.pop("skills")
    # `skills` is the free section: core's default is empty, so it names no feature and each skill has its own.
    assert Config().skills == {}
    assert shipped == Config().model_dump(exclude={"skills"})
    assert Config.model_validate({"skills": skills}).skills == skills


def test_defaults_without_environment() -> None:
    settings = load_settings({})
    assert settings.config.model_dump(exclude={"skills"}) == Config().model_dump(exclude={"skills"})
    assert settings.data_dir == ROOT / "data"
    assert settings.web_dir == ROOT / "web" / "dist"
    assert settings.site_origins == DEFAULT_ORIGINS
    assert settings.version == "dev"


def test_environment_overrides(tmp_path: Path) -> None:
    env = write(tmp_path, "timezone: UTC\nskills: {anything: {new: 1}}\n")
    env |= {
        "JARVIS_DATA_DIR": str(tmp_path),
        "JARVIS_VERSION": "abc123",
        "JARVIS_SITE_ORIGIN": " https://jarvis.test/ , http://localhost:8000 ",
    }
    settings = load_settings(env)
    assert settings.config.timezone == "UTC"
    assert settings.config.skills == {"anything": {"new": 1}}
    assert settings.data_dir == tmp_path
    assert settings.version == "abc123"
    assert settings.site_origins == ("https://jarvis.test", "http://localhost:8000")


def test_empty_config_file_gives_defaults(tmp_path: Path) -> None:
    assert load_settings(write(tmp_path, "")).config == Config()


@pytest.mark.parametrize(
    "text",
    [
        "unknown_key: 1",
        "pin: {unknown: 1}",
        "pin: {min_digits: '6'}",
        "session: {ask_face_on_reload: 1}",
        "stt: []",
        "skills: {notes: 5}",
        "backup: {hour: 24}",
        "timezone: Mars/Olympus",
        "- a list",
    ],
)
def test_bad_config_fails(tmp_path: Path, text: str) -> None:
    with pytest.raises(ValidationError):
        load_settings(write(tmp_path, text))


def test_missing_config_file_fails(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settings({"JARVIS_CONFIG": str(tmp_path / "none.yaml")})


@pytest.mark.parametrize("origin", ["jarvis.test", "ftp://jarvis.test", "http://jarvis.test/path"])
def test_bad_origin_fails(origin: str) -> None:
    with pytest.raises(ValueError, match="JARVIS_SITE_ORIGIN"):
        load_settings({"JARVIS_SITE_ORIGIN": origin})


def test_secret_is_read_and_not_printed() -> None:
    value = "not-a-" + "real-value"
    settings = load_settings({"JARVIS_HA_TOKEN": value, "JARVIS_GOOGLE_CLIENT_ID": ""})
    assert settings.secret("JARVIS_HA_TOKEN") == value
    assert settings.secret("JARVIS_GOOGLE_CLIENT_ID") is None
    assert settings.secret("MISSING") is None
    assert value not in repr(settings)


def test_env_example_has_exactly_the_four_names() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if line and not line.startswith("#")] == [
        "JARVIS_SITE_ORIGIN=",
        "JARVIS_GOOGLE_CLIENT_ID=",
        "JARVIS_GOOGLE_CLIENT_SECRET=",
        "JARVIS_HA_TOKEN=",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "pin: {min_digits: 5}",
        "pin: {max_attempts: 0}",
        "pin: {max_attempts: 11}",
        "pin: {lock_minutes: 0}",
        "session: {idle_minutes: 0}",
        "limits: {text_chars: -1}",
        "limits: {clip_bytes: 0}",
        "match: {cutoff: 101}",
        "match: {margin: -1}",
        "match: {cutoff: 50}",
        "confirm: {expires_seconds: 0}",
        "outbound_timeout_s: 0",
        "outbound_timeout_s: .inf",
        "personalities: {name_similarity: 0}",
        "stt: {cpu_threads: 0}",
        "voice_check: {cutoff: 1.5}",
        "voice_check: {confirm_min_seconds: 0}",
        "face: {cutoff: 0}",
        "voice_enrol: {min_clips: 0}",
        "backup: {keep: 0}",
        "stats: {interval_seconds: 0}",
    ],
)
def test_out_of_bounds_values_fail(tmp_path: Path, text: str) -> None:
    with pytest.raises(ValidationError):
        load_settings(write(tmp_path, text))


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("HTTPS://Jarvis.Test:443/", "https://jarvis.test"),
        ("http://localhost:80", "http://localhost"),
        ("https://jarvis.test:8443", "https://jarvis.test:8443"),
        ("http://[::1]:8000", "http://[::1]:8000"),
    ],
)
def test_origins_are_written_as_a_browser_sends_them(given: str, kept: str) -> None:
    assert load_settings({"JARVIS_SITE_ORIGIN": given}).site_origins == (kept,)


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.jarvis.test",
        "https://user@jarvis.test",
        "https://jarvis.test?x=1",
        "https://jarvis.test#x",
        "https://jarvis.test//",
        "https://jarvis.test:",
        "https://jarvis.test:0",
        "https://jarvis.test:99999",
        "https://jarvis test",
        "https://:443",
    ],
)
def test_origins_with_more_than_host_and_port_fail(origin: str) -> None:
    with pytest.raises(ValueError, match="JARVIS_SITE_ORIGIN"):
        load_settings({"JARVIS_SITE_ORIGIN": origin})
