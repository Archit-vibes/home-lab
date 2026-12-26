"""The Home Assistant service and the simulators in the compose files (R-144, R-145, R-148, R-205)."""

from __future__ import annotations

from typing import Any

import yaml

from core.config import ROOT


def _services(name: str) -> dict[str, Any]:
    return dict(yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))["services"])


def test_home_assistant() -> None:
    service = _services("compose.yaml")["homeassistant"]
    assert service["image"] == "ghcr.io/home-assistant/home-assistant:2026.12.3"
    assert service["profiles"] == ["smarthome"]
    assert service["ports"] == ["127.0.0.1:8123:8123"]
    assert "network_mode" not in service and not service.get("privileged")
    assert (service["mem_limit"], service["memswap_limit"], service["cpuset"]) == ("1g", "1g", "0-3")
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]
    assert service["pids_limit"] > 0
    assert service["restart"] == "unless-stopped"


def test_the_whole_app_stays_within_four_gib() -> None:
    limits = [service["mem_limit"] for service in _services("compose.yaml").values()]
    assert sorted(limits) == ["1g", "3g"]


def test_simulators_are_only_in_the_test_file() -> None:
    assert not {"wiz-light", "wiz-plug"} & set(_services("compose.yaml"))
    simulators = _services("compose.test.yaml")
    for name in ("wiz-light", "wiz-plug"):
        assert simulators[name]["profiles"] == ["smarthome"]
        assert all(str(port).startswith("127.0.0.1:") for port in simulators[name]["ports"])
