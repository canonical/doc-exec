# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Shared fixtures: a clean environment and a local HTTP server."""

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in list(os.environ):
        if (
            name == "DOC_EXEC_MODE"
            or name.startswith("READTHEDOCS")
            or name in ("GITHUB_TOKEN", "GH_TOKEN")
        ):
            monkeypatch.delenv(name)
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")


@pytest.fixture
def http_server():
    """Serve `routes[path_with_query]`: (status, headers, body) or callable(handler)."""
    routes: dict = {}
    requests: list = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, dict(self.headers)))
            route = routes.get(self.path, (404, {}, b""))
            status, headers, body = route(self) if callable(route) else route
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(
        routes=routes, requests=requests, base=f"http://127.0.0.1:{server.server_port}"
    )
    server.shutdown()
    server.server_close()
