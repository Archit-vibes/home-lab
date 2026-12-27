"""The real image with a real Home Assistant (simulated WiZ devices, a test fan) and the mock Google, and each of them
failing in turn. No real device and no real Google.

Run alone: `python scripts/machine_lock.py --name x -- pytest -m docker -n 0 tests/integration`. It takes
127.0.0.1:8151 to 8155, needs about 2 GB of memory, and removes its containers, network, volumes and image at the end.
"""

from __future__ import annotations

import os
import re
import secrets
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psutil
import pytest

from tests.integration.harness import PIN
from tests.integration.stack import HA_PORT, PORT, SIGN_IN_AGAIN, SMART, Deployment, deployment
from tests.smarthome.ha_stack import device, wait

pytestmark = pytest.mark.docker

ZONE = ZoneInfo("Asia/Kolkata")  # as in config/jarvis.yaml
TODAY, TOMORROW = "what's on my calendar today", "what's on my calendar tomorrow"
MAIL = "read my unread mail"
CANNOT_CONFIRM = "I couldn't confirm that it was saved. Ask me again: it will not be added twice."
WIZ = [("desk light", "wiz-light"), ("fan plug", "wiz-plug")]


@pytest.fixture(scope="module")
def running() -> Iterator[Deployment]:
    with deployment(os.environ.get("JARVIS_TEST_PROJECT", f"jarvis-stack-{os.getpid()}")) as found:
        found.google_sign_in()
        entities = found.wiz_entities()
        found.link("desk light", next(e for e in entities if e.startswith("light.")))
        found.link("fan plug", next(e for e in entities if e.startswith("switch.")))
        found.link("test fan", "fan.test_fan")
        yield found


@pytest.fixture
def stack(running: Deployment) -> Iterator[Deployment]:
    running.google(reset=True)
    running.unlock()
    yield running
    assert running.healthy()
    assert "unhandled_error" not in running.compose("logs", "jarvis")


def at(day: int, clock: str) -> str:
    """An event's start, `day` days from today."""
    return f"{datetime.now(ZONE).date() + timedelta(days=day)}T{clock}:00+05:30"


# Google, by the mock


def test_reads_show_what_the_mock_holds_now(stack: Deployment) -> None:
    """R-029, R-030, R-032, R-113, R-115."""
    assert stack.told(TODAY) == ("ok", "You have nothing on your calendar today.")
    assert stack.told(MAIL) == ("ok", "You have no unread mail in your inbox.")
    marker = f"MARKER{secrets.token_hex(4)}"
    today = str(datetime.now(ZONE).date())
    for title, start in (
        (f"late {marker}", at(0, "23:30")),
        (f"early {marker}", at(0, "00:00")),
        (f"next {marker}", at(1, "00:00")),
        (f"after {marker}", at(2, "00:00")),
        (f"holiday {marker}", today),
    ):
        stack.google(event={"title": title, "start": start})
    for number in range(7):
        stack.google(mail={"sender": f"S{number} {marker} <s@example.com>", "subject": f"subject {number} {marker}"})
    status, reply = stack.told(TODAY)
    assert (status, [line.split(": ")[-1] for line in reply.splitlines()[1:]]) == (
        "ok",
        [f"{title} {marker}" for title in ("holiday", "early", "late")],
    )
    assert stack.told(TOMORROW)[1].splitlines()[1:] == [f"12 AM: next {marker}"]
    status, reply = stack.told(MAIL)
    assert status == "ok" and "7 unread" in reply
    assert re.findall(r"subject (\d)", reply) == ["6", "5", "4", "3", "2"]
    assert "BODY-TEXT" not in reply
    seen = stack.google()["requests"]
    assert {request["method"] for request in seen} == {"GET"}
    # Nothing of it is kept, in the database, in any file of the container or in its log.
    script = (
        "import pathlib, sys;"
        "files = [p for d in ('/data', '/tmp') for p in pathlib.Path(d).rglob('*') if p.is_file()];"
        "print(len(files), sum(sys.argv[1].encode() in p.read_bytes() for p in files))"
    )
    files, holding = stack.python(script, marker).split()
    assert int(files) >= 2 and holding == "0"
    assert marker not in stack.compose("logs", "jarvis")


def test_an_event_is_saved_by_one_yes_only(stack: Deployment) -> None:
    """R-031, R-042, R-043, R-045, D-064, against the real image."""
    title = f"dentist {secrets.token_hex(3)}"
    command = f"add {title} on tomorrow at 5 pm"
    asked = stack.say(command)
    assert asked["status"] == "confirm"
    assert title in asked["reply"] and "5 PM, for 60 minutes, to your main calendar?" in asked["reply"]
    assert stack.told("yes")[0] == "unknown"  # over HTTP a bare yes was not asked for
    with stack.page() as page, stack.page() as other:
        assert page.ask("c1", command)["status"] == "confirm"
        assert other.ask("c1", "yes")["status"] == "unknown"
        assert page.ask("c2", "yes")["status"] == "unknown"
        assert page.ask("c3", command)["status"] == "confirm"
        assert page.ask("c4", "no")["status"] == "cancelled"
        assert stack.titles() == []
        assert page.ask("c5", command)["status"] == "confirm"
        assert page.ask("c6", "yes")["status"] == "ok"
        assert page.ask("c7", "yes")["status"] == "unknown"
    (event,) = stack.google()["events"]
    assert event["summary"] == title
    assert event["start"]["dateTime"] == at(1, "17:00")
    assert event["end"]["dateTime"] == at(1, "18:00")


READS = [(TODAY, "GET /calendar"), (TOMORROW, "GET /calendar"), (MAIL, "GET /gmail"), (MAIL, "/messages/")]


@pytest.mark.parametrize(
    ("kind", "reply"),
    [
        ("500", "Google has a problem right now (error 500)."),
        ("forbidden", "Google refused that request (error 403)."),
        ("html", "Google sent an answer I couldn't read."),
        ("empty", "Google sent an answer I couldn't read."),
        ("drop", "I couldn't reach Google."),
        ("half", "I couldn't reach Google."),
    ],
)
@pytest.mark.parametrize(("command", "request_"), READS)
def test_a_read_that_fails_says_why(stack: Deployment, command: str, request_: str, kind: str, reply: str) -> None:
    stack.google(mail={"sender": "a@example.com", "subject": "x"})
    stack.google_fault(request_, kind)
    assert stack.told(command) == ("error", reply)


@pytest.mark.parametrize(("command", "request_"), READS)
def test_a_slow_google_is_given_up_and_holds_up_nobody(stack: Deployment, command: str, request_: str) -> None:
    """R-128: 30 s of silence ends within 12 s, and a time command meanwhile is answered within 2 s."""
    stack.google(mail={"sender": "a@example.com", "subject": "x"})
    stack.google_fault(request_, "slow")
    with ThreadPoolExecutor(1) as pool, stack.page() as page:
        waiting = pool.submit(stack.timed, command)
        wait(lambda: any(request_.split()[-1] in r["path"] for r in stack.google()["requests"]), 10, "the request")
        page.say("c1", "what time is it")
        assert page.receive(timeout=2)["status"] == "ok"
        status, reply, took = waiting.result()
    assert (status, reply) == ("error", "Google is not responding.")
    assert took < 12


@pytest.mark.parametrize("kind", ["lost_reply", "half", "slow", "500", "drop", "html", "empty"])
def test_an_insert_that_went_wrong_is_safe_to_repeat(stack: Deployment, kind: str) -> None:
    """R-133, D-030: never "added" without proof, and one event after asking again."""
    title = f"visit {kind} {secrets.token_hex(3)}"
    command = f"add {title} on tomorrow at 6 pm"
    stack.google_fault("POST /calendar", kind, times=1, seconds=3600)  # else a slow one is saved in a later test
    assert stack.yes_to(stack.say(command)) == ("error", CANNOT_CONFIRM)
    inserts = [r for r in stack.google()["requests"] if r["method"] == "POST"]
    assert len(inserts) == 1  # no retry by itself
    status, reply = stack.yes_to(stack.say(command))
    assert status == "ok" and reply.startswith(f"Added “{title}”")
    assert stack.titles() == [title]


def test_expired_and_revoked_sign_ins(stack: Deployment) -> None:
    """R-130."""
    stack.google(expire=True)
    assert stack.told(TODAY)[0] == "ok"
    assert [r["path"] for r in stack.google()["requests"]].count("/token") == 1
    stack.google(revoke=True)
    try:
        for command in (TODAY, TOMORROW, MAIL):
            assert stack.told(command) == ("error", SIGN_IN_AGAIN)
        title = f"revoked {secrets.token_hex(3)}"
        assert stack.yes_to(stack.say(f"add {title} on tomorrow at 7 pm")) == ("error", SIGN_IN_AGAIN)
        assert stack.titles() == []
    finally:
        stack.google_sign_in()
    assert stack.told(TODAY)[0] == "ok"  # without a restart


def test_google_offline(stack: Deployment) -> None:
    """R-126."""
    stack.compose("stop", "mock-google")
    try:
        for command in (TODAY, TOMORROW, MAIL):
            status, reply, took = stack.timed(command)
            assert (status, reply) == ("error", "I couldn't reach Google.")
            assert took < 12
        status, reply = stack.yes_to(stack.say("add offline on tomorrow at 7 pm"))
        assert (status, reply) == ("error", "I couldn't reach Google. Nothing was saved.")
        assert stack.told("note while google is away") == ("ok", "Noted.")
    finally:
        stack.compose("start", "--wait", "mock-google")
        stack.google_sign_in()  # the mock keeps its sign-ins in memory only
    assert stack.told(TODAY)[0] == "ok"
    assert "offline" not in stack.titles()  # it holds its sample events again
    assert "POST" not in {r["method"] for r in stack.google()["requests"] if r["path"].startswith("/calendar")}


# Home Assistant, the real one


def on_off(name: str, state: bool) -> str:
    return f"{name.capitalize()} is {'on' if state else 'off'}."


@pytest.mark.parametrize(("name", "service"), WIZ)
def test_on_off_and_status_follow_the_device(stack: Deployment, name: str, service: str) -> None:
    """R-033 to R-035, R-122, R-205: read from the simulator, also when something else changed it."""
    for state in (True, False):
        assert stack.told(f"turn {name} {'on' if state else 'off'}") == ("ok", on_off(name, state))
        assert device(service, "getPilot")["state"] is state
        for _ in range(3):  # D-065: unchanged, and still answering
            assert stack.told(f"is {name} on") == ("ok", on_off(name, state))
            assert stack.states()[name] == ("on" if state else "off")
    for state in (True, False):
        device(service, "setPilot", {"state": state})
        assert stack.told(f"is {name} on") == ("ok", on_off(name, state))
        device(service, "setPilot", {"state": not state})
        assert stack.states()[name] == ("off" if state else "on")


def test_a_fan_works_too(stack: Deployment) -> None:
    """R-124, with a test entity."""
    for state in ("on", "off"):
        assert stack.told(f"turn test fan {state}") == ("ok", f"Test fan is {state}.")
        assert stack.state("input_boolean.test_fan") == state
        assert stack.told("is test fan on") == ("ok", f"Test fan is {state}.")
    stack.request("POST", "/api/services/fan/turn_on", json={"entity_id": "fan.test_fan"})
    assert stack.told("is test fan on") == ("ok", "Test fan is on.")
    assert stack.states()["test fan"] == "on"
    assert stack.told("turn test fan off")[0] == "ok"


@pytest.mark.parametrize(("name", "service"), WIZ)
def test_a_stopped_device_is_never_done(stack: Deployment, name: str, service: str) -> None:
    """R-123. The other device goes on working."""
    other, other_service = next(pair for pair in WIZ if pair[0] != name)
    says = (f"{name.capitalize()} is not responding.", f"{name.capitalize()} is offline.")
    stack.compose("stop", service)
    try:
        for command in (f"is {name} on", f"turn {name} on", f"turn {name} off", f"is {name} on"):
            status, reply, took = stack.timed(command)
            assert status == "error" and reply in says, (command, reply)
            assert took < 15, command
        assert stack.states()[name] == "offline"
        assert stack.told(f"turn {other} on") == ("ok", on_off(other, True))
        assert device(other_service, "getPilot")["state"] is True
        assert stack.states()[other] == "on"
        assert stack.told(f"turn {other} off")[0] == "ok"
    finally:
        stack.compose("start", service)
    wait(lambda: stack.told(f"turn {name} on") == ("ok", on_off(name, True)), 90, f"{name} back", every=2)
    assert device(service, "getPilot")["state"] is True
    assert stack.told(f"turn {name} off")[0] == "ok"


def test_a_home_assistant_that_hangs(stack: Deployment) -> None:
    """R-128: paused, it accepts connections and never answers."""
    stack.docker("pause", stack.container("homeassistant"))
    try:
        for command in ("turn desk light on", "is desk light on"):
            with ThreadPoolExecutor(1) as pool, stack.page() as page:
                waiting = pool.submit(stack.timed, command)
                page.say("c1", "what time is it")
                assert page.receive(timeout=2)["status"] == "ok"
                status, reply, took = waiting.result()
            assert (status, reply) == ("error", "Home Assistant is not responding.")
            assert took < 12
        assert set(stack.states().values()) == {"offline"}
        assert stack.site.get(f"{SMART}/entities").status_code == 503
    finally:
        stack.docker("unpause", stack.container("homeassistant"))
    wait(lambda: stack.told("turn desk light off")[0] == "ok", 60, "the light again", every=1)
    assert device("wiz-light", "getPilot")["state"] is False


def test_home_assistant_stopped_and_started_again(stack: Deployment) -> None:
    """R-127, R-120: the devices are up, and nothing reaches them past Home Assistant. Jarvis starts without it."""
    before = device("wiz-light", "getPilot")["state"]
    stack.compose("stop", "homeassistant")
    try:
        for restarted in (False, True):
            if restarted:
                stack.compose("restart", "jarvis")
                wait(stack.healthy, 60, "Jarvis healthy without Home Assistant")
            for command in ("turn desk light on", "turn desk light off", "is desk light on"):
                status, reply, took = stack.timed(command)
                assert (status, reply) == ("error", "Home Assistant is offline.")
                assert took < 12
            assert stack.states() == {"desk light": "offline", "fan plug": "offline", "test fan": "offline"}
            assert stack.site.get(f"{SMART}/entities").status_code == 503
            assert stack.told("note without devices") == ("ok", "Noted.")
        assert device("wiz-light", "getPilot")["state"] is before
    finally:
        stack.compose("start", "homeassistant")
        stack.wait_started()
    for name, service in WIZ:
        wait(lambda name=name: stack.told(f"turn {name} on") == ("ok", on_off(name, True)), 90, name, every=2)  # type: ignore[misc]
        assert device(service, "getPilot")["state"] is True
        assert stack.told(f"is {name} on") == ("ok", on_off(name, True))
        assert stack.told(f"turn {name} off")[0] == "ok"


def test_a_wrong_token(stack: Deployment) -> None:
    """R-129: said once per command, at most two tries, and the token is in neither the reply nor the log."""
    wrong = f"wrong-{secrets.token_hex(12)}"

    def refused() -> int:
        return stack.compose("logs", "homeassistant").count("Login attempt or request with invalid authentication")

    stack.start_jarvis(wrong)
    try:
        for command in ("turn desk light on", "is desk light on"):
            before = refused()
            assert stack.told(command) == ("error", "Home Assistant sign-in failed. Check JARVIS_HA_TOKEN.")
            assert 1 <= refused() - before <= 2, command
        assert stack.site.get(f"{SMART}/devices").status_code == 503
        assert wrong not in stack.compose("logs", "jarvis")
    finally:
        stack.start_jarvis(stack.token)
    assert device("wiz-light", "getPilot")["state"] is False
    assert stack.told("turn desk light on") == ("ok", on_off("desk light", True))
    assert stack.told("turn desk light off")[0] == "ok"


# Jarvis itself


def test_killed_in_the_middle(stack: Deployment) -> None:
    """R-135: during an insert and with a question open. The session, links and sign-in outlive it."""
    title = f"killed {secrets.token_hex(3)}"
    pending = stack.say(f"add never {title} on tomorrow at 8 pm")["confirm"]["id"]
    with stack.page() as page:
        asked = page.ask("c1", f"add {title} on tomorrow at 8 pm")
        stack.google_fault("POST /calendar", "slow", times=1, seconds=3600)
        page.send("confirm", id="c2", confirm_id=asked["confirm"]["id"], answer="yes")
        wait(lambda: any(r["method"] == "POST" for r in stack.google()["requests"]), 10, "the insert")
        assert stack.site.post("/api/command", json={"text": f"add never {title} on tomorrow at 9 pm"}).is_success
        stack.docker("kill", stack.container("jarvis"))
    stack.compose("start", "--wait", "jarvis")
    assert stack.rows("PRAGMA integrity_check") == [["ok"]]
    assert stack.site.post("/api/confirm", json={"id": pending, "answer": "yes"}).status_code == 404
    assert stack.told("yes") == ("unknown", "There is nothing to confirm.")
    assert len([r for r in stack.google()["requests"] if r["method"] == "POST"]) == 1  # not sent again
    assert stack.titles() == []
    assert stack.told(TODAY)[0] == "ok"
    assert set(stack.states()) == {"desk light", "fan plug", "test fan"}


def test_twenty_notes_at_once(stack: Deployment) -> None:
    """R-138, beside commands that wait for other services."""
    marker = secrets.token_hex(4)
    slow = ["is desk light on", TODAY, MAIL, "server status"]
    with ThreadPoolExecutor(24) as pool:
        replies = list(pool.map(stack.told, [f"note {marker} {n}" for n in range(20)] + slow))
    assert replies[:20] == [("ok", "Noted.")] * 20
    assert [status for status, _ in replies[20:]] == ["ok"] * 4
    kept = [text for (text,) in stack.rows(f"SELECT text FROM notes WHERE text LIKE '{marker}%'")]
    assert sorted(kept) == sorted(f"{marker} {n}" for n in range(20))
    assert "database is locked" not in stack.compose("logs", "jarvis")


def test_limits_ports_and_no_gpu(stack: Deployment) -> None:
    """R-144, R-145, R-147, R-148, read from the containers and from this machine's listening sockets."""
    found = {service: stack.inspect(service)["HostConfig"] for service in ("jarvis", "homeassistant")}
    assert {host["CpusetCpus"] for host in found.values()} == {"0-3"}
    assert sum(host["Memory"] for host in found.values()) <= 4 * 1024**3
    for host in found.values():
        assert host["Memory"] > 0 and host["MemorySwap"] == host["Memory"]
        assert host["NetworkMode"] != "host" and not host["Privileged"]
        assert not host["DeviceRequests"] and host["Runtime"] == "runc"
        assert [b["HostIp"] for bindings in host["PortBindings"].values() for b in bindings] == ["127.0.0.1"]
    listening = [c.laddr for c in psutil.net_connections("tcp") if c.status == psutil.CONN_LISTEN and c.laddr]
    for port in (PORT, HA_PORT):
        assert {address.ip for address in listening if address.port == port} == {"127.0.0.1"}
    assert stack.python("import torch; print(torch.cuda.is_available(), torch.version.cuda)") == "False None"
    packages = stack.python("import importlib.metadata as m; print(*[d.metadata['Name'] for d in m.distributions()])")
    assert len(packages.split()) > 20
    assert not re.search(r"nvidia|cuda|cupy|onnxruntime-gpu|triton", packages, re.IGNORECASE)


def test_no_secret_is_in_the_logs(stack: Deployment) -> None:
    log = stack.compose("logs", "jarvis")
    assert "unlocked" in log
    for secret in (stack.token, "example-client-secret", stack.site.cookies["jarvis_session"], "access-", "refresh-"):
        assert secret not in log
    assert not re.search(rf"\b{PIN}\b", log)
