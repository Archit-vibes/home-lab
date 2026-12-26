"""An outside service that can misbehave: the path asked for says how."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Self


class Service:
    def __init__(self) -> None:
        self.asked = threading.Event()
        self.release = threading.Event()  # ends the slow answers
        self.requests: list[str] = []
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                name = self.path.removeprefix("/")
                service.requests.append(name)
                service.asked.set()
                if name == "slow":
                    service.release.wait()
                    self.close_connection = True
                    return
                body = b"<html>" if name == "bad" else b'{"text": "all good"}'
                self.send_response({"locked": 401, "moved": 302}.get(name, 200))
                self.send_header("Location", "/good")
                self.send_header("Content-Length", str(len(body) + (100 if name == "half" else 0)))
                self.end_headers()
                self.wfile.write(body)
                self.close_connection = True

            def log_message(self, format: str, *args: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release.set()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
