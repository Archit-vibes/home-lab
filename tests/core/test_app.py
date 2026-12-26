from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.db.migrate import MigrationError, connect
from core.main import build_app
from tests.fakes.app import local_client, running, settings_for

GARBAGE = b"this is not sqlite " * 1000


def test_health_ok_and_database_created(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "test"}
    assert (tmp_path / "data" / "jarvis.db").is_file()


def test_health_503_before_the_skills_have_loaded(tmp_path: Path) -> None:
    client = local_client(create_app(settings_for(tmp_path)))  # never started
    assert client.get("/api/health").status_code == 503


def test_health_503_when_the_database_stops_reading(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        for name in ("jarvis.db", "jarvis.db-wal"):
            (tmp_path / "data" / name).write_bytes(GARBAGE)
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "version": "test"}


def test_health_503_and_nothing_else_when_the_database_is_not_a_database(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "jarvis.db").write_bytes(GARBAGE)
    with running(tmp_path) as client:
        assert client.get("/api/health").status_code == 503
        response = client.post("/api/command", json={"text": "note x"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "unavailable"


def test_health_503_when_data_dir_cannot_be_made(tmp_path: Path) -> None:
    (tmp_path / "data").write_text("a file where the folder should be", encoding="utf-8")
    with running(tmp_path) as client:
        assert client.get("/api/health").status_code == 503


def test_a_database_newer_than_the_code_refuses_to_start(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    connection = connect(tmp_path / "data" / "jarvis.db")
    connection.execute("INSERT INTO schema_migrations VALUES ('core', 99, 'then')")
    connection.close()
    with pytest.raises(MigrationError):
        create_app(settings_for(tmp_path))


def test_static_files_are_served_and_api_wins(tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "api").mkdir(parents=True)
    (web / "index.html").write_text("<p>page</p>", encoding="utf-8")
    (web / "api" / "health").write_text("shadow", encoding="utf-8")
    with running(tmp_path, web_dir=web) as client:
        assert client.get("/").text == "<p>page</p>"
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/missing").status_code == 404


def test_static_files_do_not_escape_web_dir(tmp_path: Path) -> None:
    web = tmp_path / "web"
    web.mkdir()
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")
    with running(tmp_path, web_dir=web) as client:
        assert client.get("/%2e%2e/outside.txt").status_code == 404


def test_no_interactive_docs_outside_the_api(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_build_app_reads_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path))
    app = build_app()
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
        assert client.get("/api/health").status_code == 200
    assert app.state.models.stt is not None  # adapters load on first use; missing files are logged, not raised
