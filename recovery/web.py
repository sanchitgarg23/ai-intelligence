"""The incident page. It listens only on this computer and runs nothing without your click.

No script runs in the page, and everything shown from logs or the AI is escaped.
"""
import html
import json
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import connectors
from recovery import gate as gates
from recovery import watch as watching
from recovery.desk import BUSY, Desk, evidence

STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#1d1d1f}
h2{font-size:1.05rem;margin-top:1.8rem}pre{background:#f4f4f5;padding:.6rem;white-space:pre-wrap;word-break:break-word}
.action{border:2px solid #1d4ed8;border-radius:.5rem;padding:1rem}.bad{color:#b91c1c;font-weight:600}
.good{color:#15803d;font-weight:600}button{font:inherit;padding:.4rem 1rem}input[type=text]{font:inherit;width:22rem}"""


def show(format: str, value: float) -> str:
    return f"{value:.1%}" if format == "percent" else f"{value:.2f}s" if format == "seconds" else f"{value:.1f}/s"


def needs(number: dict[str, Any]) -> str:
    """The recovery limit of one health number, in words."""
    words = []
    for side, limit in number["recovered"].items():
        text = f"{limit:.0%}" if number["format"] == "percent" else f"{limit:g}s"
        words.append(f"{'above' if side == 'above' else 'under'} {text}")
    return " and ".join(words)


def e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _form(path: str, token: str, proposal_id: str, inner: str) -> str:
    return (f'<form method="post" action="{path}"><input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="proposal" value="{e(proposal_id)}">{inner}</form>')


def page(desk: Desk, token: str, run_folder: Path) -> str:
    a, p = desk.answer, desk.proposal
    refresh = '<meta http-equiv="refresh" content="3">' if desk.phase in BUSY else ""
    parts = [f"<!doctype html><meta charset=utf-8>{refresh}<title>Incident {e(desk.incident_id)}</title>"
             f"<style>{STYLE}</style><h1>Incident {e(desk.incident_id)}</h1>"
             f"<p>Status: <b>{e(desk.phase)}</b></p>"]
    if desk.message:
        parts.append(f'<p class="bad">{e(desk.message)}</p>')
    if desk.progress:
        g = desk.progress
        spec = connectors.active().spec
        shown = ", ".join(f"{n['label']} {'no data' if g.get(n['key']) is None else show(n['format'], g[n['key']])} "
                          f"(needs {needs(n)})" for n in watching.ruled(spec))
        unit = next((n["unit"] for n in spec.health if n.get("unit")), "requests")
        verdict = {True: '<span class="good">RECOVERED</span>', False: '<span class="bad">NOT RECOVERED</span>'}
        parts.append(f"<h2>Recovery (decided by rules, not by AI)</h2><p>{e(shown)}, "
                     f"healthy for {e(g.get('good_for', 0))}s of {spec.recovery['hold_seconds']}s. "
                     f"Accepted about {e(g.get('accepted', 0))} {e(unit)}, limited about {e(g.get('limited', 0))}. "
                     f"{verdict.get(g.get('recovered'), 'watching...')}</p>")
    parts.append(f"<h2>Cause</h2><p><b>{e(a.get('root_cause_category'))}</b> in <b>{e(a.get('affected_service'))}"
                 f"</b>, confidence {e(a.get('confidence'))}</p><p>{e(a.get('explanation'))}</p>")
    skeptic = a.get("skeptic") or []
    parts.append("<h2>Skeptic</h2><p>" + (e("; then ".join(
        f"{v['verdict']} (tested {v['tested']}, {v['new_tool_calls']} new checks)" for v in skeptic))
        if skeptic else "No Skeptic result for this answer.") + "</p>")
    parts.append("<h2>Proposed action</h2><div class=action>")
    if p.problem:
        parts.append(f"<p><code>{e(p.action)}</code></p><p class=bad>It cannot run: {e(p.problem)}</p>")
    else:
        risk, undo = gates.ABOUT[p.action]
        parts.append(f"<p><code>{e(p.text)}</code></p><p>Risk: {e(risk)}<br>To reverse: {e(undo)}</p>")
    if desk.phase == "waiting for you":
        if not p.problem:
            parts.append(_form("/approve", token, p.id, "<button>Approve and run exactly this</button>"))
        parts.append(_form("/reject", token, p.id,
                           '<p><input type="text" name="reason" required maxlength="300" '
                           'placeholder="Why not? (required)"> <button>Reject</button></p>'))
    parts.append("</div>")
    if offer := desk.reverse_offer():
        parts.append("<h2>Reverse the action that did not help</h2>"
                     + _form("/approve", token, offer.id, f"<button>{e(offer.text)}</button>"))
    parts.append("<h2>Key evidence</h2>")
    for item in evidence(run_folder / desk.run_id, a):
        parts.append(f"<p><b>{e(item['id'])}</b> {e(item['tool'])} {e(json.dumps(item['arguments']))}</p>"
                     f"<pre>{e(item['result'][:700])}</pre>")
    return "".join(parts)


def make_server(desk: Desk, run_folder: Path, port: int) -> tuple[ThreadingHTTPServer, str]:
    token = secrets.token_hex(16)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def _local(self) -> bool:
            """Refuse other host names and other websites' forms."""
            here = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in here and (
                origin is None or urllib.parse.urlsplit(origin).netloc in here)

        def _send(self, code: int, body: str, location: str = "") -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                             "frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            if location:
                self.send_header("Location", location)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if not self._local():
                return self._send(403, "refused")
            if self.path != "/":
                return self._send(404, "not found")
            self._send(200, page(desk, token, run_folder))

        def do_POST(self) -> None:
            length = min(int(self.headers.get("Content-Length") or 0), 4000)
            form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(length).decode()).items()}
            if not self._local() or not secrets.compare_digest(form.get("token", "").encode(), token.encode()):
                desk.gate.audit.add("refused", desk.incident_id, "unknown", action=self.path,
                                    result="request without the page's token")
                return self._send(403, "refused: use the buttons on the page")
            try:
                if self.path == "/approve":
                    desk.approve(form.get("proposal", ""))
                elif self.path == "/reject":
                    desk.reject(form.get("proposal", ""), form.get("reason", ""))
                else:
                    return self._send(404, "not found")
            except gates.Refused as error:
                return self._send(409, f"<p>Refused: {e(error)}</p><p><a href='/'>Back</a></p>")
            self._send(303, "", location="/")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler), token
