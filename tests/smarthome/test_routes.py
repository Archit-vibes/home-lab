"""The routes of contracts section 7, and the devices table."""

from __future__ import annotations

import asyncio
import shutil
import time
from pathlib import Path

import pytest

from core.config import ROOT
from core.context import HttpClient
from integrations.homeassistant import HomeAssistant
from tests.fakes.app import query, running, say, shipped_skills
from tests.fakes.homeassistant import HA_AUTH, FakeHomeAssistant
from tests.smarthome.support import DEVICES, ROUTES, jarvis, link, linked


def test_entities_lists_lights_switches_and_fans_only(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with jarvis(tmp_path, home.url) as client:
        assert client.get(f"{ROUTES}/entities").json() == {
            "items": [
                {"entity_id": "fan.test_fan", "friendly_name": "Test fan"},
                {"entity_id": "light.wiz_light", "friendly_name": "WiZ light"},
                {"entity_id": "switch.wiz_plug", "friendly_name": "WiZ plug"},
            ]
        }


def test_a_long_friendly_name_is_cut(tmp_path: Path, home: FakeHomeAssistant) -> None:
    home.add("light.long", name="x" * 5000)
    with jarvis(tmp_path, home.url) as client:
        items = client.get(f"{ROUTES}/entities").json()["items"]
        assert max(len(item["friendly_name"]) for item in items) == 100


# R-121
def test_a_new_name_works_at_once_and_delete_ends_it(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with jarvis(tmp_path, home.url) as client:
        device_id = link(client, "  lamp ", "light.wiz_light")
        assert say(client, "turn lamp on")["reply"] == "Lamp is on."
        assert client.delete(f"{ROUTES}/devices/{device_id}").json() == {"deleted": True}
        assert say(client, "turn lamp off")["status"] == "error"
        assert home.states["light.wiz_light"] == "on"


@pytest.mark.parametrize("name", ["lamp", "Lamp!", "the lamp"])
def test_a_duplicate_name_is_refused(tmp_path: Path, home: FakeHomeAssistant, name: str) -> None:
    with jarvis(tmp_path, home.url) as client:
        link(client, "lamp", "light.wiz_light")
        response = client.post(f"{ROUTES}/devices", json={"name": name, "entity_id": "switch.wiz_plug"})
        assert (response.status_code, response.json()["error"]["code"]) == (409, "conflict")


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "entity_id": "light.wiz_light"},
        {"name": " .!", "entity_id": "light.wiz_light"},
        {"name": "the", "entity_id": "light.wiz_light"},
        {"name": "x" * 61, "entity_id": "light.wiz_light"},
        {"name": "lamp", "entity_id": "light.nothing"},
        {"name": "lamp", "entity_id": "sensor.other"},
        {"name": "lamp"},
        {"name": 5, "entity_id": "light.wiz_light"},
    ],
)
def test_a_bad_device_is_refused(tmp_path: Path, home: FakeHomeAssistant, body: dict[str, object]) -> None:
    with jarvis(tmp_path, home.url) as client:
        response = client.post(f"{ROUTES}/devices", json=body)
        assert (response.status_code, response.json()["error"]["code"]) == (400, "bad_request")
        assert query(client, "SELECT * FROM devices") == []


@pytest.mark.parametrize("device_id", ["99", str(2**70)])
def test_deleting_what_is_not_there(tmp_path: Path, home: FakeHomeAssistant, device_id: str) -> None:
    with jarvis(tmp_path, home.url) as client:
        response = client.delete(f"{ROUTES}/devices/{device_id}")
        assert (response.status_code, response.json()["error"]["code"]) == (404, "not_found")


# R-122
def test_devices_and_their_states(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        home.states["light.wiz_light"] = "on"
        home.states["switch.wiz_plug"] = "unavailable"
        items = client.get(f"{ROUTES}/devices").json()["items"]
        assert [(i["name"], i["entity_id"], i["state"]) for i in items] == [
            ("desk light", DEVICES["desk light"], "on"),
            ("fan plug", DEVICES["fan plug"], "offline"),
            ("test fan", DEVICES["test fan"], "off"),
        ]
        assert sum(path.endswith("update_entity") for _, path, _ in home.calls) == 3


def test_unchanged_devices_keep_their_state(tmp_path: Path, home: FakeHomeAssistant) -> None:
    home.states["switch.wiz_plug"] = "on"
    with linked(tmp_path, home) as client:
        for _ in range(2):
            assert [item["state"] for item in client.get(f"{ROUTES}/devices").json()["items"]] == ["off", "on", "off"]
            assert say(client, "is fan plug on")["reply"] == "Fan plug is on."


@pytest.mark.parametrize("fault", ["the call hangs", "no second report"])
def test_a_silent_device_is_shown_offline_without_holding_up_the_others(
    tmp_path: Path, home: FakeHomeAssistant, fault: str
) -> None:
    if fault == "the call hangs":
        home.delay["switch.wiz_plug"] = 30
    else:
        home.dead.add("switch.wiz_plug")
    with linked(tmp_path, home, timeout_s=0.5) as client:
        states = [item["state"] for item in client.get(f"{ROUTES}/devices").json()["items"]]
        assert states == ["off", "offline", "off"]


@pytest.mark.parametrize("fault", ["offline", "slow"])
def test_home_assistant_down_still_lists_the_names(tmp_path: Path, home: FakeHomeAssistant, fault: str) -> None:
    with linked(tmp_path, home):
        pass
    if fault == "slow":
        home.delay["/api/"] = 30
    url = home.url if fault == "slow" else "http://127.0.0.1:9"
    with jarvis(tmp_path, url, timeout_s=0.5) as client:
        items = client.get(f"{ROUTES}/devices").json()["items"]
        assert [(item["name"], item["state"]) for item in items] == [(name, "offline") for name in DEVICES]
        response = client.get(f"{ROUTES}/entities")
        assert (response.status_code, response.json()["error"]["code"]) == (503, "unavailable")
        assert "Home Assistant is" in response.json()["error"]["message"]
        assert client.delete(f"{ROUTES}/devices/{items[0]['id']}").status_code == 200


# AC-08
def test_a_wrong_token_on_the_screen(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        home.token = "another"
        for path in ("devices", "entities"):
            home.calls.clear()
            response = client.get(f"{ROUTES}/{path}")
            assert response.status_code == 503
            assert response.json()["error"]["message"] == "Home Assistant sign-in failed. Check JARVIS_HA_TOKEN."
            assert len(home.calls) == 1


def test_no_token_on_the_screen(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with jarvis(tmp_path, home.url, token=None) as client:
        assert client.get(f"{ROUTES}/devices").json() == {"items": []}
        response = client.get(f"{ROUTES}/entities")
        assert response.status_code == 503
        assert "JARVIS_HA_TOKEN missing" in response.json()["error"]["message"]
        assert home.calls == []


# R-007, R-010
def test_removing_the_skill_keeps_the_app_and_its_table(tmp_path: Path, home: FakeHomeAssistant) -> None:
    skills = shipped_skills(tmp_path)
    shutil.copytree(ROOT / "skills" / "smarthome", skills / "smarthome", ignore=shutil.ignore_patterns("tests"))
    with jarvis(tmp_path, home.url, skills_dir=skills) as client:
        link(client, "desk light", "light.wiz_light")
    shutil.rmtree(skills / "smarthome")
    with running(tmp_path, skills_dir=skills) as client:
        assert client.get("/api/health").status_code == 200
        assert say(client, "note still here")["status"] == "ok"
        home.calls.clear()
        assert say(client, "turn desk light on")["status"] != "ok"
        assert home.calls == []
        state = client.app.state  # type: ignore[attr-defined]
        assert state.skills.params("smarthome", "turn_on") is None  # what the editor shows as unavailable
        assert [row["name"] for row in query(client, "SELECT name FROM devices")] == ["desk light"]


def test_two_askers_at_once_are_not_fooled_by_each_other(home: FakeHomeAssistant) -> None:
    """Each update_entity makes the entity report by itself, which must not pass for the dead device's answer."""
    home.dead.add("switch.wiz_plug")

    async def ask_twice() -> list[set[str]]:
        http = HttpClient(5)
        assistant = HomeAssistant(http, home.url, HA_AUTH)

        async def ask(after: float) -> set[str]:
            await asyncio.sleep(after)
            return (await assistant.fresh(["switch.wiz_plug"]))[1]

        try:
            return list(await asyncio.gather(ask(0), ask(1)))
        finally:
            await http.close()

    assert asyncio.run(ask_twice()) == [{"switch.wiz_plug"}] * 2


@pytest.mark.parametrize("dead", [False, True])
@pytest.mark.parametrize("lateness", ["late_read", "stall"])
def test_a_late_first_read_does_not_change_the_verdict(
    tmp_path: Path, home: FakeHomeAssistant, lateness: str, dead: bool
) -> None:
    """One read, or all reads for a while, are served 1 s after the refresh: the answer is then already in them."""
    home.states["switch.wiz_plug"] = "on"
    if dead:
        home.dead.add("switch.wiz_plug")
    with linked(tmp_path, home) as client:
        setattr(home, lateness, 1.0)
        reply = say(client, "is fan plug on")["reply"]
        assert reply == ("Fan plug is not responding." if dead else "Fan plug is on.")


# All of Home Assistant slow: the reads keep their place behind the refresh. Only the reads slow: no proof either
# way, so never the old state (R-123).
@pytest.mark.parametrize(
    ("slow", "dead", "states"),
    [
        ("/api/", False, ["off", "on", "off"]),
        ("/api/", True, ["off", "offline", "off"]),
        ("/api/template", False, ["offline", "offline", "off"]),
        ("/api/template", True, ["offline", "offline", "off"]),
    ],
)
def test_every_read_a_second_late(
    tmp_path: Path, home: FakeHomeAssistant, slow: str, dead: bool, states: list[str]
) -> None:
    home.states["switch.wiz_plug"] = "on"
    if dead:
        home.dead.add("switch.wiz_plug")
    with linked(tmp_path, home) as client:
        home.delay[slow] = 1
        started = time.monotonic()
        items = client.get(f"{ROUTES}/devices").json()["items"]
        assert time.monotonic() - started < 10  # R-122
        assert [item["state"] for item in items] == states


def test_an_answer_that_came_before_the_first_read_is_asked_for_again(home: FakeHomeAssistant) -> None:
    """Just after a switch the device is asked at once, and both reports fall between two reads (BL-52)."""
    home.add("switch.plug", "on")
    home.polled = {"switch.plug"}
    home.stall = 0.6  # the first ask sees one new report time, the second is served normally
    home.dead = {"switch.plug"}

    async def ask() -> set[str]:
        client = HttpClient(5)
        try:
            asked = asyncio.create_task(HomeAssistant(client, home.url, HA_AUTH).fresh(["switch.plug"]))
            await asyncio.sleep(0.2)
            home.dead = set()
            return (await asked)[1]
        finally:
            await client.close()

    assert asyncio.run(ask()) == set()


def test_linked_device_names_are_offered_to_speech_to_text(tmp_path: Path, home: FakeHomeAssistant) -> None:
    with linked(tmp_path, home) as client:
        offered = client.portal.call(client.app.state.skills.hint_words)  # type: ignore[union-attr, attr-defined, call-arg]
    assert sorted(offered) == sorted(DEVICES)
