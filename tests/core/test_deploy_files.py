"""compose.yaml and the Dockerfile hold what contracts section 13 asks for."""

import re
from fnmatch import fnmatch

import pytest
import yaml

from core.config import ROOT


def test_compose_service() -> None:
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert list(compose["services"]) == ["jarvis", "homeassistant"]
    jarvis = compose["services"]["jarvis"]
    assert jarvis["ports"] == ["127.0.0.1:8000:8000"]
    mounted = [f"./{name}:/app/{name}:ro" for name in ("config", "skills", "personalities")]
    assert jarvis["volumes"] == ["jarvis-data:/data", "jarvis-models:/models", *mounted]
    assert jarvis["cap_drop"] == ["ALL"]
    assert jarvis["security_opt"] == ["no-new-privileges:true"]
    assert jarvis["pids_limit"] > 0
    assert jarvis["logging"]["options"] == {"max-size": "10m", "max-file": "3"}
    assert (jarvis["mem_limit"], jarvis["cpuset"], jarvis["restart"]) == ("3g", "0-3", "unless-stopped")
    assert "/api/health" in jarvis["healthcheck"]["test"][-1]


def test_dockerfile_pins_images_and_drops_root() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    images = re.findall(r"^FROM (\S+)", text, re.MULTILINE)
    assert images
    assert all(re.search(r":\d+\.\d+\.\d+-", image) for image in images)
    assert re.findall(r"^USER (\S+)", text, re.MULTILINE) == ["jarvis"]


def test_image_holds_every_part_of_the_app_and_logs_no_requests() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for folder in ("core", "config", "skills", "personalities", "integrations"):
        assert f"COPY {folder}/ {folder}/" in text
        assert f"!{folder}" in ignore
    assert '"--no-access-log"' in text.splitlines()[-1]


def test_nothing_is_served_beyond_this_machine() -> None:
    """R-203: until unlock exists no port leaves 127.0.0.1 and nothing turns on Tailscale Serve."""
    composes = sorted(ROOT.glob("*compose*.y*ml"))
    assert composes
    for path in composes:
        for service in yaml.safe_load(path.read_text(encoding="utf-8"))["services"].values():
            assert service.get("network_mode") != "host", path.name
            for port in service.get("ports", []):
                assert str(port).startswith("127.0.0.1:"), (path.name, port)
    scripts = [path for path in (ROOT / "scripts").rglob("*") if path.is_file() and path.suffix != ".pyc"]
    for path in [*composes, *scripts, ROOT / "Dockerfile", ROOT / "README.md", ROOT / ".env.example"]:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"tailscale\s+(serve|funnel)\b|TS_SERVE_CONFIG", text, re.IGNORECASE), path.name


def test_lock_files_pin_every_version() -> None:
    for name in ("requirements.lock", "requirements-dev.lock", "requirements-speech.lock"):
        lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        packages = [line for line in lines if line and not line.startswith((" ", "#"))]
        assert packages
        assert all("==" in line for line in packages), name


@pytest.mark.parametrize(
    "name",
    [
        "core/server.pem",
        "config/private.key",
        "config/google_token.json",
        "skills/x/token.json",
        "web/credentials-1.json",
        "core/client_secret_1.json",
        "config/.env",
        "skills/x/.env.local",
        "core/jarvis.db",
        "core/jarvis.db-wal",
        "web/data.sqlite3",
    ],
)
def test_secrets_and_databases_stay_out_of_the_image(name: str) -> None:
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    patterns = [line.removeprefix("**/") for line in lines if line.startswith("**/")]
    assert any(fnmatch(name.rsplit("/", 1)[-1], pattern) for pattern in patterns), name
