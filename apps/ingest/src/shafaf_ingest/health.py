"""A tiny HTTP endpoint for the worker: ``/livez``, ``/readyz`` and Prometheus ``/metrics`` (port 9602 locally)."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/metrics":
            body, kind = generate_latest(), CONTENT_TYPE_LATEST
        elif self.path in {"/livez", "/readyz"}:
            body, kind = b'{"status":"ok"}', "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:  # no access log: probes would fill it
        return


def serve(port: int) -> HTTPServer:
    server = HTTPServer(("0.0.0.0", port), Handler)  # noqa: S104 - container port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
