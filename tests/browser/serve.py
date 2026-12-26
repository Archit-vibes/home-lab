"""Run the real app for one browser test: `python -m tests.browser.serve <json options>`.

It prints `ready <port>` once it answers, and stops when its standard input closes, so it can't outlive the test run.
"""

from __future__ import annotations

import json
import socket
import sys
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import uvicorn

from core.app import create_app
from core.config import load_settings
from core.main import load_models
from tests.fakes.app import FakeClock


class _Server(uvicorn.Server):
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started and sockets:
            print("ready", sockets[0].getsockname()[1], flush=True)


def main() -> None:
    options = json.loads(sys.argv[1])
    listener = socket.socket()
    listener.bind(("127.0.0.1", options["port"]))
    settings = replace(
        load_settings(
            {
                "JARVIS_DATA_DIR": options["data"],
                "JARVIS_SITE_ORIGIN": f"http://127.0.0.1:{listener.getsockname()[1]}",
                "JARVIS_VERSION": "browser-test",
            }
        ),
        skills_dir=Path(options["skills"]),
        web_dir=Path(options["web"]),
    )
    clock = FakeClock(datetime.fromisoformat(options["now"])) if options["now"] else None
    # The kind of loop the app has on Linux. Python's default loop on Windows can hang at shutdown after a browser
    # drops a connection (its `_call_connection_lost` raises ConnectionResetError).
    loop = "asyncio:SelectorEventLoop"
    server = _Server(uvicorn.Config(create_app(settings, load_models(settings), clock), access_log=False, loop=loop))

    def stop_with_parent() -> None:
        sys.stdin.read()
        server.should_exit = True

    threading.Thread(target=stop_with_parent, daemon=True).start()
    server.run(sockets=[listener])


if __name__ == "__main__":
    main()
