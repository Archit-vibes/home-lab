import socket
import sys
import threading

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


def test_docker_flag_runs_the_checks_with_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    given: list[list[str]] = []

    def fake(local: list[check.Check]) -> bool:
        given.append([step.name for step in local])
        return False

    monkeypatch.setattr(check, "checks", lambda: [python("pass", "a")])
    monkeypatch.setattr(check, "check_with_docker", fake)
    assert check.main(["--docker"]) == 1
    assert given == [["a"]]


def test_wrong_python_is_said_in_one_line(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def forbidden() -> list[check.Check]:
        raise AssertionError("no check may run")

    monkeypatch.setattr(check, "NEEDED_MODULES", ("json", "no_such_module_for_jarvis"))
    monkeypatch.setattr(check, "checks", forbidden)
    assert check.main([]) == 1
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1
    assert "no_such_module_for_jarvis" in out[0] and ".venv" in out[0] and "json" not in out[0]


def fake_docker(monkeypatch: pytest.MonkeyPatch, failing_step: str = "") -> list[check.Check]:
    ran: list[check.Check] = []

    def fake(step: check.Check) -> check.Result:
        ran.append(step)
        return check.Result(step.name, step.name != failing_step, 0, "")

    monkeypatch.setattr(check, "port_free", lambda _: True)
    monkeypatch.setattr(check, "run", fake)
    monkeypatch.setattr(check, "request_app", lambda _: check.Result("health and page", True, 0, ""))
    return ran


LOCAL = [check.Check("local", ["unused"])]


def test_docker_runs_every_step_and_every_local_check(monkeypatch: pytest.MonkeyPatch) -> None:
    ran = fake_docker(monkeypatch)
    assert check.check_with_docker(LOCAL)
    names = [step.name for step in ran]
    assert sorted(names) == sorted(
        ["local", "image build", "speech imports", "speech audio", "container healthy", "remove"]
    )


def test_local_failure_fails_the_docker_run(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_docker(monkeypatch, "local")
    assert not check.check_with_docker(LOCAL)


def test_local_checks_and_the_two_speech_checks_overlap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each barrier only opens when both sides are running at the same time."""
    builds = threading.Barrier(2, timeout=10)
    speech = threading.Barrier(2, timeout=10)

    def fake(step: check.Check) -> check.Result:
        if step.name in ("local", "image build"):
            builds.wait()
        if step.name.startswith("speech"):
            speech.wait()
        return check.Result(step.name, True, 0, "")

    monkeypatch.setattr(check, "port_free", lambda _: True)
    monkeypatch.setattr(check, "run", fake)
    monkeypatch.setattr(check, "request_app", lambda _: check.Result("health and page", True, 0, ""))
    assert check.check_with_docker(LOCAL)


def test_busy_port_starts_nothing_in_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    ran = fake_docker(monkeypatch)
    monkeypatch.setattr(check, "port_free", lambda _: False)
    assert not check.check_with_docker(LOCAL)
    assert [step.name for step in ran] == ["local"]


@pytest.mark.parametrize("failing_step", ["image build", "speech audio", "container healthy", "remove"])
def test_docker_check_always_removes_its_own_project(monkeypatch: pytest.MonkeyPatch, failing_step: str) -> None:
    ran = fake_docker(monkeypatch, failing_step)
    assert not check.check_with_docker([])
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
