"""What the unlock tests do over HTTP."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests.fakes.app import PIN


def pin_try(client: TestClient, typed: str = PIN) -> Any:
    return client.post("/api/auth/pin", json={"pin": typed})


def face_try(client: TestClient, image: bytes) -> Any:
    return client.post("/api/auth/face", content=image, headers={"Content-Type": "image/jpeg"})


def code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def start(client: TestClient, kind: str = "face", typed: str = PIN) -> Any:
    return client.post("/api/enroll", json={"kind": kind, "pin": typed})


def sample(
    client: TestClient, id: str, data: bytes, source: str | None = "phone", content_type: str = "image/jpeg"
) -> Any:
    headers = {"Content-Type": content_type} | ({"X-Source": source} if source else {})
    return client.post(f"/api/enroll/{id}/sample", content=data, headers=headers)


def enrol_face(client: TestClient, image: bytes, count: int = 5) -> None:
    id = start(client).json()["id"]
    for _ in range(count):
        assert sample(client, id, image).status_code == 200
    assert client.post(f"/api/enroll/{id}/finish").json() == {"saved": count}
