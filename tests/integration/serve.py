"""Run the real app in its own process for the integration tests.

The same app and server as `uvicorn core.main:build_app --factory`, except that the skills and personalities folders
can be chosen and the port is a free one. Prints the port, then serves until stdin closes, so a server never outlives
the test run that started it.
"""

from __future__ import annotations

import os
import socket
import threading
from dataclasses import replace
from pathlib import Path

import uvicorn

from core.app import create_app
from core.config import load_settings
from core.main import load_models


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
    server = uvicorn.Server(uvicorn.Config(create_app(settings, load_models(settings)), access_log=False))

    def stop_when_stdin_closes() -> None:
        while os.read(0, 1):
            pass
        server.should_exit = True

    threading.Thread(target=stop_when_stdin_closes, daemon=True).start()
    print(port, flush=True)
    server.run(sockets=[listener])


if __name__ == "__main__":
    main()
