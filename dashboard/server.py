"""The local dashboard server: Live, Replay and Results. It listens only on this computer."""
import json
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from dashboard import site
from dashboard.live import Live
from recovery import gate as gates

TYPES = {"index.html": "text/html; charset=utf-8", "style.css": "text/css; charset=utf-8",
         "app.js": "text/javascript; charset=utf-8", "live.js": "text/javascript; charset=utf-8"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def make_server(live: Live, port: int) -> tuple[ThreadingHTTPServer, str]:
    token = secrets.token_hex(16)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def _local(self) -> bool:
            """Refuse other host names and other websites' requests."""
            here = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in here and (origin is None or urllib.parse.urlsplit(origin).netloc in here)

        def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, value: Any) -> None:
            self._send(code, json.dumps(value).encode())

        def do_GET(self) -> None:
            if not self._local():
                return self._json(403, {"error": "refused"})
            path = self.path.split("?")[0]
            if path == "/api/live":
                return self._json(200, live.state())
            if path == "/data.js":
                return self._send(200, site.data_js(live=True, token=token).encode(), "text/javascript; charset=utf-8")
            name = "index.html" if path == "/" else path.lstrip("/")
            if name in TYPES:
                return self._send(200, (site.STATIC / name).read_bytes(), TYPES[name])
            self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            length = min(int(self.headers.get("Content-Length") or 0), 4000)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "bad request"})
            if not self._local() or not secrets.compare_digest(str(body.get("token", "")).encode(), token.encode()):
                if live.desk:
                    live.desk.gate.audit.add("refused", live.incident_id() or "-", "unknown", action=self.path,
                                             result="request without the page's token")
                return self._json(403, {"error": "refused: use the buttons on the page"})
            try:
                if self.path == "/api/live/start":
                    live.start()
                elif self.path == "/api/live/approve":
                    live.approve(str(body.get("proposal", "")))
                elif self.path == "/api/live/reject":
                    live.reject(str(body.get("proposal", "")), str(body.get("reason", "")))
                else:
                    return self._json(404, {"error": "not found"})
            except gates.Refused as error:
                return self._json(409, {"error": str(error)})
            self._json(200, {"ok": True})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler), token
