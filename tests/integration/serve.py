"""Run the real app in its own process for the integration tests.

The app and the server of the Dockerfile's command, with its options, except that the skills and personalities folders
can be chosen and the port is a free one. Prints the port, then serves until stdin closes, so a server never outlives
the test run that started it.
"""

from __future__ import annotations

import json
import os
import socket
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import uvicorn
from fastapi.routing import APIRoute

from core.app import create_app
from core.config import ROOT, load_settings
from core.main import Connections, load_models


def image_command() -> list[str]:
    """The CMD of the Dockerfile, so that the tests meet the same protocol class and limits as the container."""
    lines = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
    (command,) = (line.removeprefix("CMD ") for line in lines if line.startswith("CMD "))
    found: list[str] = json.loads(command)
    return found


def http_routes(items: Any, prefix: str = "") -> list[tuple[str, str]]:
    """(method, path) of every HTTP route the app has, those of skills included. Mounted files are left out."""
    found: list[tuple[str, str]] = []
    for item in items:
        if isinstance(item, APIRoute):
            found += [(method, prefix + item.path) for method in sorted(item.methods or ())]
        elif router := getattr(item, "original_router", None):
            found += http_routes(router.routes, prefix + item.include_context.prefix)
    return found


def main() -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)  # clients may connect from now on; they are answered once the app has started
    port = listener.getsockname()[1]
    env = {**os.environ, "JARVIS_SITE_ORIGIN": f"http://127.0.0.1:{port}"}
    settings = replace(
        load_settings(env),
        skills_dir=Path(env["TEST_SKILLS_DIR"]),
        personalities_dir=Path(env["TEST_PERSONALITIES_DIR"]),
        web_dir=Path(env["TEST_WEB_DIR"]),
    )
    Connections.limits = settings.config.limits  # as `build_app` does
    app = create_app(settings, load_models(settings))
    Path(env["TEST_ROUTES_FILE"]).write_text(json.dumps(http_routes(app.routes)), encoding="utf-8")
    options = uvicorn.main.make_context("uvicorn", image_command()[1:]).params
    config = uvicorn.Config(
        app,
        http=options["http"],
        ws_max_size=options["ws_max_size"],
        ws_ping_timeout=options["ws_ping_timeout"],
        proxy_headers=options["proxy_headers"],
        access_log=options["access_log"],
    )
    server = uvicorn.Server(config)

    def stop_when_stdin_closes() -> None:
        while os.read(0, 1):
            pass
        server.should_exit = True

    threading.Thread(target=stop_when_stdin_closes, daemon=True).start()
    print(port, flush=True)
    server.run(sockets=[listener])


if __name__ == "__main__":
    main()
