"""How names are compared and the closest one is picked (D-037)."""

import pytest

from skills.smarthome.devices import Device, closest, name_key, url_problem


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Desk Light", "desk light"),
        ("the desk light.", "desk light"),
        ("THE  desk-light", "desk light"),
        ("thermostat", "thermostat"),
        ("lamp by the door", "lamp by the door"),
        ("the", ""),
        ("!?", ""),
    ],
)
def test_name_key(name: str, key: str) -> None:
    assert name_key(name) == key


def test_closest() -> None:
    devices = [Device(i, name, name, f"light.l{i}") for i, name in enumerate(["desk light", "desk lamp", "fan"])]
    assert closest("desk lite", devices) == devices[0]
    assert closest("fann", devices) == devices[2]
    assert closest("anything", []) is None


def test_url_problem() -> None:
    assert url_problem("http://homeassistant:8123") is None
    assert url_problem("http://user@homeassistant:8123") is not None
    assert url_problem(None) is not None
