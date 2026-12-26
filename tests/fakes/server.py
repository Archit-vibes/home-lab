"""A real uvicorn server on a free port, in a thread, with the protocol class of the image."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import uvicorn
from fastapi import FastAPI

from core import main

WAIT = 15


@dataclass(frozen=True)
class Served:
    app: FastAPI
    port: int
    uvicorn: uvicorn.Server
    loop: asyncio.AbstractEventLoop


@contextmanager
def serve(app: FastAPI) -> Iterator[Served]:
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=0,
        http=main.Connections,
        ws_max_size=1_048_576,
        proxy_headers=False,
        access_log=False,
        log_config=None,
    )
    server = uvicorn.Server(config)
    loop = asyncio.SelectorEventLoop()  # the kind the Linux image runs
    thread = threading.Thread(target=lambda: asyncio.run(server.serve(), loop_factory=lambda: loop), daemon=True)
    thread.start()
    deadline = time.monotonic() + WAIT
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "the server did not start"
        time.sleep(0.02)
    try:
        yield Served(app, server.servers[0].sockets[0].getsockname()[1], server, loop)
    finally:
        server.should_exit = server.force_exit = True
        thread.join(WAIT)
