"""HTTP front door for the dispatch service on a real TCP socket.

The server is the standard library ThreadingHTTPServer. Handlers do
not capture planner functions at import time: each request resolves
the dispatch callback at call time, so the code that answers is the
code currently in the workspace tree. Tests may inject their own
callback, and the compose api service uses the default one.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _default_dispatch(day):
    from .service import dispatch_day

    return dispatch_day(day)


def _default_health():
    from .service import health_probe

    return health_probe()


def make_handler(dispatch_callback=None, health_callback=None):
    """Build a request handler class bound to the given callbacks."""
    dispatch = dispatch_callback or _default_dispatch
    health = health_callback or _default_health

    class DispatchHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            pass

        def _send_json(self, status, payload):
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            if self.path == "/health":
                report = health()
                status = 200 if report.get("status") == "ok" else 503
                self._send_json(status, report)
            elif self.path == "/":
                self._send_json(200, {
                    "service": "grid-dispatch",
                    "endpoints": ["/health", "/plan", "/check",
                                  "/settle", "/replay"],
                })
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self):
            try:
                payload = self._read_json()
                if self.path == "/plan":
                    day = payload.get("day", payload)
                    self._send_json(200, dispatch(day))
                elif self.path == "/check":
                    from .checker import validate_plan

                    violations = validate_plan(payload["day"],
                                               payload["plan"])
                    self._send_json(200, {
                        "valid": not violations,
                        "violations": violations,
                    })
                elif self.path == "/settle":
                    from .settlement import settle

                    self._send_json(
                        200, settle(payload["day"], payload["plan"]))
                elif self.path == "/replay":
                    from .replay import replay_checkpoint

                    self._send_json(200, replay_checkpoint(
                        payload["checkpoint"], payload.get("day")))
                else:
                    self._send_json(404, {"error": "not found"})
            except (ValueError, KeyError, TypeError) as error:
                self._send_json(400, {"error": str(error)})

    return DispatchHandler


def make_server(host="127.0.0.1", port=8080, dispatch_callback=None,
                health_callback=None):
    """Create a ThreadingHTTPServer ready to serve on host and port."""
    handler = make_handler(dispatch_callback, health_callback)
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def serve(host="0.0.0.0", port=8080):
    """Serve forever; used by the compose api service."""
    server = make_server(host, port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0
