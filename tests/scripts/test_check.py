import socket
import sys

import pytest

from scripts import check


def python(code: str, name: str = "c") -> check.Check:
    return check.Check(name, [sys.executable, "-c", code])


def test_all_passing(capsys: pytest.CaptureFixture[str]) -> None:
    assert check.run_parallel([python("print('one')", "a"), python("print('two')", "b")])
    out = capsys.readouterr().out
    assert "PASS  a" in out
    assert "PASS  b" in out


def test_one_failure_fails_the_run_and_the_others_still_run(capsys: pytest.CaptureFixture[str]) -> None:
    failing = python("import sys; print('why it failed'); sys.exit(3)", "bad")
    assert not check.run_parallel([failing, python("print('fine')", "good")])
    out = capsys.readouterr().out
    assert "FAIL  bad" in out
    assert "why it failed" in out
    assert "PASS  good" in out


def test_missing_program_is_a_failure() -> None:
    result = check.run(check.Check("none", ["no-such-program-for-jarvis"]))
    assert not result.passed
    assert "could not start" in result.output


def test_main_exit_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check, "checks", lambda: [python("raise SystemExit(1)")])
    assert check.main([]) == 1
    monkeypatch.setattr(check, "checks", lambda: [python("pass")])
    assert check.main([]) == 0


def test_docker_failure_fails_main(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check, "checks", lambda: [python("pass")])
    monkeypatch.setattr(check, "docker_check", lambda: False)
    assert check.main(["--docker"]) == 1


def test_docker_check_refuses_a_busy_port_and_starts_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(_: check.Check) -> check.Result:
        raise AssertionError("nothing may be started")

    monkeypatch.setattr(check, "port_free", lambda _: False)
    monkeypatch.setattr(check, "run", forbidden)
    assert not check.docker_check()


@pytest.mark.parametrize("failing_step", ["image build", "container healthy", "remove"])
def test_docker_check_always_removes_its_own_project(monkeypatch: pytest.MonkeyPatch, failing_step: str) -> None:
    ran: list[check.Check] = []

    def fake(step: check.Check) -> check.Result:
        ran.append(step)
        return check.Result(step.name, step.name != failing_step, 0, "")

    monkeypatch.setattr(check, "port_free", lambda _: True)
    monkeypatch.setattr(check, "run", fake)
    monkeypatch.setattr(check, "request_app", lambda _: check.Result("health and page", True, 0, ""))
    assert not check.docker_check()
    assert ran[-1].name == "remove"
    projects = {step.command[3] for step in ran}
    assert len(projects) == 1
    assert projects.pop().startswith("jarvis-check-")


def test_port_free_sees_a_listener() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert not check.port_free(port)
    assert check.port_free(port)
