from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.config import Settings, load_settings
from core.main import build_app


def settings_for(tmp_path: Path, **changes: Path) -> Settings:
    settings = load_settings({"JARVIS_DATA_DIR": str(tmp_path / "data"), "JARVIS_VERSION": "test"})
    return replace(settings, web_dir=changes.get("web_dir", tmp_path / "no-web"))


def test_health_ok_and_database_created(tmp_path: Path) -> None:
    response = TestClient(create_app(settings_for(tmp_path))).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "test"}
    assert (tmp_path / "data" / "jarvis.db").is_file()


def test_health_503_when_database_is_not_a_database(tmp_path: Path) -> None:
    client = TestClient(create_app(settings_for(tmp_path)))
    (tmp_path / "data" / "jarvis.db").write_bytes(b"this is not sqlite " * 100)
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "version": "test"}


def test_health_503_when_data_dir_cannot_be_made(tmp_path: Path) -> None:
    (tmp_path / "data").write_text("a file where the folder should be", encoding="utf-8")
    response = TestClient(create_app(settings_for(tmp_path))).get("/api/health")
    assert response.status_code == 503


def test_static_files_are_served_and_api_wins(tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "api").mkdir(parents=True)
    (web / "index.html").write_text("<p>page</p>", encoding="utf-8")
    (web / "api" / "health").write_text("shadow", encoding="utf-8")
    client = TestClient(create_app(settings_for(tmp_path, web_dir=web)))
    assert client.get("/").text == "<p>page</p>"
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/missing").status_code == 404


def test_static_files_do_not_escape_web_dir(tmp_path: Path) -> None:
    web = tmp_path / "web"
    web.mkdir()
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")
    client = TestClient(create_app(settings_for(tmp_path, web_dir=web)))
    assert client.get("/%2e%2e/outside.txt").status_code == 404


def test_no_interactive_docs_outside_the_api(tmp_path: Path) -> None:
    client = TestClient(create_app(settings_for(tmp_path)))
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_build_app_reads_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path))
    assert TestClient(build_app()).get("/api/health").status_code == 200
