"""compose.yaml and the Dockerfile hold what contracts section 13 asks for."""

import re

import yaml

from core.config import ROOT


def test_compose_service() -> None:
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert list(compose["services"]) == ["jarvis"]
    jarvis = compose["services"]["jarvis"]
    assert jarvis["ports"] == ["127.0.0.1:8000:8000"]
    assert jarvis["volumes"] == ["jarvis-data:/data", "jarvis-models:/models"]
    assert (jarvis["mem_limit"], jarvis["cpuset"], jarvis["restart"]) == ("3g", "0-3", "unless-stopped")
    assert "/api/health" in jarvis["healthcheck"]["test"][-1]


def test_dockerfile_pins_images_and_drops_root() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    images = re.findall(r"^FROM (\S+)", text, re.MULTILINE)
    assert images
    assert all(re.search(r":\d+\.\d+\.\d+-", image) for image in images)
    assert re.findall(r"^USER (\S+)", text, re.MULTILINE) == ["jarvis"]


def test_lock_files_pin_every_version() -> None:
    for name in ("requirements.lock", "requirements-dev.lock", "requirements-speech.lock"):
        lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        packages = [line for line in lines if line and not line.startswith((" ", "#"))]
        assert packages
        assert all("==" in line for line in packages), name
