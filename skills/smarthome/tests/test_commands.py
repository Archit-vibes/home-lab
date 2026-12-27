"""on, off and status against the fake Home Assistant (contracts sections 6, 11 and 14)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fakes.app import history, say
from tests.fakes.homeassistant import FakeHomeAssistant
from tests.smarthome.support import DEVICES, jarvis, linked


@pytest.mark.parametrize(("name", "entity_id"), sorted(DEVICES.items()))
def test_on_and_off_for_light_switch_and_fan(
    tmp_path: Path, home: FakeHomeAssistant, name: str, entity_id: str
) -> None:
    domain = entity_id.split(".")[0]
    with linked(tmp_path, home) as client:
        for state in ("on", "off"):
            result = say(client, f"turn {name} {state}")
            assert (result["status"], result["reply"]) == ("ok", f"{name.capitalize()} is {state}.")
            assert home.states[entity_id] == state
        assert home.services() == [(f"{domain}/turn_on", entity_id), (f"{domain}/turn_off", entity_id)]


@pytest.mark.parametrize("state", ["on", "off"])
def test_status_reads_a_change_made_outside_jarvis(tmp_path: Path, home: FakeHomeAssistant, state: str) -> None:
    with linked(tmp_path, home) as client:
        home.states["light.wiz_light"] = state
        assert say(client, "is desk light on")["reply"] == f"Desk light is {state}."
        assert ("POST", "/api/services/homeassistant/update_entity", "light.wiz_light") in home.calls
        assert home.services() == []


def test_done_is_said_only_once_the_state_is_read_back(tmp_path: Path, home: FakeHomeAssistant) -> None:
    home.lag = 3
    with linked(tmp_path, home) as client:
        assert say(client, "turn desk light on")["reply"] == "Desk light is on."
        assert home.states["light.wiz_light"] == "on"


def test_a_device_that_does_not_change_is_not_done(tmp_path: Path, home: FakeHomeAssistant) -> None:
    home.stuck.add("switch.wiz_plug")
    with linked(tmp_path, home) as client:
        result = say(client, "turn fan plug on")
        assert (result["status"], result["reply"]) == ("error", "I asked, but fan plug still reads off.")


# R-188, AC-06
@pytest.mark.parametrize("command", ["turn The Desk Light off", "turn desk light off.", "Turn desk-light off"])
def test_the_exact_name_ignoring_case_punctuation_and_the(
    tmp_path: Path, home: FakeHomeAssistant, command: str
) -> None:
    home.add("light.lamp", "on", "Desk lamp")
    home.states["light.wiz_light"] = "on"
    with linked(tmp_path, home) as client:
        client.post("/api/skills/smarthome/devices", json={"name": "desk lamp", "entity_id": "light.lamp"})
        assert say(client, command)["reply"] == "Desk light is off."
        assert (home.states["light.wiz_light"], home.states["light.lamp"]) == ("off", "on")


# AC-06, R-040, R-188
@pytest.mark.parametrize(
    ("command", "closest"),
    [
        ("turn desk off", "desk"),
        ("turn disco ball on", ""),
    ],
)
def test_another_name_switches_nothing_and_names_the_closest(
    tmp_path: Path, home: FakeHomeAssistant, command: str, closest: str
) -> None:
    home.add("light.lamp", name="Desk lamp")
    with linked(tmp_path, home) as client:
        client.post("/api/skills/smarthome/devices", json={"name": "desk lamp", "entity_id": "light.lamp"})
        home.calls.clear()
        result = say(client, command)
        assert result["status"] == "error"
        assert "I have no device called" in result["reply"]
        assert f"The closest is {closest}" in result["reply"]
        assert home.calls == []


# D-075
@pytest.mark.parametrize(
    ("command", "reply"),
    [
        ("turn desk lite on", "Desk light is on."),
        ("turn the fan plugs on", "Fan plug is on."),
        ("is desk lite on", "Desk light is off."),
    ],
)
def test_a_name_close_to_one_device_only_means_that_one(
    tmp_path: Path, home: FakeHomeAssistant, command: str, reply: str
) -> None:
    home.add("light.lamp", name="Desk lamp")
    with linked(tmp_path, home) as client:
        client.post("/api/skills/smarthome/devices", json={"name": "desk lamp", "entity_id": "light.lamp"})
        before = home.states["light.lamp"]
        assert say(client, command)["reply"] == reply
        assert home.states["light.lamp"] == before


def test_with_nothing_linked(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with jarvis(tmp_path, home.url) as client:
        assert say(client, "turn desk light on")["reply"] == "No devices are linked yet. Add one on the Devices screen."


# R-123
@pytest.mark.parametrize("command", ["turn fan plug on", "turn fan plug off", "is fan plug on"])
def test_an_unavailable_device_is_offline_and_never_done(tmp_path: Path, home: FakeHomeAssistant, command: str) -> None:
    with linked(tmp_path, home) as client:
        home.states["switch.wiz_plug"] = "unavailable"
        result = say(client, command)
        assert (result["status"], result["reply"]) == ("error", "Fan plug is offline.")
        assert home.services() == []


@pytest.mark.parametrize("command", ["turn fan plug on", "is fan plug on"])
def test_a_device_that_does_not_answer(tmp_path: Path, home: FakeHomeAssistant, command: str) -> None:
    home.delay["switch.wiz_plug"] = 30
    with linked(tmp_path, home, timeout_s=0.5) as client:
        result = say(client, command)
        assert (result["status"], result["reply"]) == ("error", "Fan plug is not responding.")


def test_a_refused_command(tmp_path: Path, home: FakeHomeAssistant) -> None:
    """As Home Assistant answers when newer WiZ firmware rejects an unsigned command (R-125)."""
    home.fail["/api/services/switch/"] = 500
    with linked(tmp_path, home) as client:
        result = say(client, "turn fan plug on")
        assert result["reply"] == "Home Assistant could not turn on fan plug. Check that it is online."
        assert result["status"] == "error"


def test_a_device_removed_from_home_assistant(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        del home.states["switch.wiz_plug"]
        assert say(client, "turn fan plug on")["reply"] == "Fan plug is no longer in Home Assistant."


def test_an_unknown_state_is_not_guessed(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        home.states["switch.wiz_plug"] = "unknown"
        assert say(client, "is fan plug on")["reply"] == "I don't know whether fan plug is on."


# R-123: Home Assistant still shows the last state of a device that was just unplugged.
def test_a_silent_wiz_device_is_not_reported_from_memory(tmp_path: Path, home: FakeHomeAssistant) -> None:
    home.dead.add("switch.wiz_plug")
    with linked(tmp_path, home) as client:
        result = say(client, "is fan plug on")
        assert (result["status"], result["reply"]) == ("error", "Fan plug is not responding.")


def test_an_entity_that_is_not_polled_needs_no_second_report(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        assert say(client, "is test fan on")["reply"] == "Test fan is off."


# R-127
@pytest.mark.parametrize("command", ["turn desk light on", "turn desk light off", "is desk light on"])
def test_home_assistant_offline(tmp_path: Path, home: FakeHomeAssistant, command: str) -> None:
    with linked(tmp_path, home):
        pass
    with jarvis(tmp_path, "http://127.0.0.1:9") as client:  # nothing listens there; the app still starts
        assert client.get("/api/health").status_code == 200
        result = say(client, command)
        assert (result["status"], result["reply"]) == ("error", "Home Assistant is offline.")


# R-128
def test_home_assistant_not_responding(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home, timeout_s=0.5) as client:
        home.delay["/api/"] = 30
        result = say(client, "turn desk light on")
        assert result["reply"] == "Home Assistant is not responding."
        assert say(client, "what time is it")["status"] == "ok"


# AC-08, R-129
def test_a_wrong_token_says_sign_in_failed_and_is_tried_once(
    tmp_path: Path, home: FakeHomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with linked(tmp_path, home) as client:
        home.token = "another"
        result = say(client, "turn desk light on")
        assert (result["status"], result["reply"]) == ("error", "Home Assistant sign-in failed. Check JARVIS_HA_TOKEN.")
        assert len(home.calls) == 1
        assert "fake-ha-token" not in caplog.text
        assert "fake-ha-token" not in str(history(client))


# R-131
@pytest.mark.parametrize(
    "body", [b"<html>", b"{}", b"null", b"[" * 100_000, b"\xff\xfe"], ids=["html", "object", "null", "deep", "bytes"]
)
def test_an_unreadable_answer(tmp_path: Path, home: FakeHomeAssistant, body: bytes) -> None:
    with linked(tmp_path, home) as client:
        home.body = body
        result = say(client, "is desk light on")
        assert result["reply"] == "Home Assistant sent an answer I could not read."


def test_bad_items_are_skipped(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        home.body = (
            b'[1, null, {}, {"entity_id": 5}, {"entity_id": "fan.test_fan"}, '
            b'{"entity_id": "fan.test_fan", "state": "on"}]'
        )
        assert say(client, "is test fan on")["reply"] == "Test fan is on."


def test_server_error(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        home.fail["/api/states"] = 500
        assert say(client, "is desk light on")["reply"] == "Home Assistant could not do that."


def test_not_set_up_without_a_token(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with jarvis(tmp_path, home.url, token=None) as client:
        result = say(client, "turn desk light on")
        assert result["reply"] == "smarthome is not set up yet: JARVIS_HA_TOKEN missing."
        assert home.calls == []


@pytest.mark.parametrize("url", ["homeassistant:8123", "ftp://x", "http://", "http://ha:port", 5])
def test_a_bad_url_is_refused_at_start(tmp_path: Path, url: object) -> None:
    with jarvis(tmp_path, url) as client:  # type: ignore[arg-type]
        reply = say(client, "turn desk light on")["reply"]
        assert reply.startswith("smarthome is not set up: url must be")
