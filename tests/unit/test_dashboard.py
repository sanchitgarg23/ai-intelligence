"""The dashboard: recordings, results, the static site, the local server, and that INTERVIEW.md and README stay true."""
import json
import re
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from conftest import ROOT
from dashboard import interview, readme, recording, results, server, site
from tools import secretscan

STATIC = ROOT / "dashboard" / "static"

TRACE = """# Investigation of inc-x

Model: m

# Commander (round 0)
## AI answer 1  (2026-01-01T10:00:00+00:00)
10 tokens in, 5 out, 1s
Plan first.
- asks for `post_plan` {}

## Submitted answer
```json
{"causes": [{"category": "bad_data", "idea": "i"}], "tasks": {"logs": "a"}}
```
Accepted by the checks.
# Logs (round 0)
## AI answer 1  (2026-01-01T10:00:05+00:00)
10 tokens in, 5 out, 1s
Look at errors.
- asks for `search_logs` {}

### L1: search_logs {"level": "ERROR"}
```
{"matching_lines": 3}
```
# Metrics (round 0)
## AI answer 1  (2026-01-01T10:00:02+00:00)
10 tokens in, 5 out, 1s
- asks for `get_db_activity` {}

### M1: get_db_activity {}
```
[]
```
## Submitted answer
```json
{"findings": [{"claim": "c", "evidence_ids": ["M1"], "confidence": 50, "disproved_if": "d"}]}
```
REJECTED: evidence id L9 does not exist
## Submitted answer
```json
{"findings": [{"claim"
"""


def test_a_trace_becomes_events_in_the_order_they_happened() -> None:
    events = recording.parse_trace(TRACE)
    assert [(e["agent"], e["kind"]) for e in events] == [
        ("commander", "plan"), ("metrics", "check"), ("metrics", "findings"), ("logs", "check")]
    assert [e["step"] for e in events] == [1, 2, 3, 4]               # metrics (10:00:02) before logs (10:00:05)
    assert events[3]["evidence_id"] == "L1" and events[3]["note"] == "Look at errors."
    assert events[2]["accepted"] is False and "L9" in events[2]["problem"]  # the half-written block was skipped


def test_long_text_is_shortened_but_not_lost_silently() -> None:
    long = recording.clip("x" * 5000, 100)
    assert len(long) < 140 and long.endswith("(shortened)")
    assert recording.shorten({"a": ["y" * 5000]})["a"][0].endswith("(shortened)")


def rows(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_results_are_calculated_from_the_saved_scores() -> None:
    data = results.build()
    for key, (label, folder) in results.ROUNDS.items():
        saved = rows(folder / "scores.json")
        for method in data["rounds"][key]["methods"]:
            mine = [r for r in saved if r["method"] == method["method"] and not r["healthy"]]
            assert method["strict"] == sum(r["cause_right"] for r in mine)
            assert method["second"] == sum(r["cause_right_second"] for r in mine)
            assert method["n"] == len(mine)
        live = data["rounds"][key]["live"]
        assert len(live) == 10 and f"{sum(x['recovered'] for x in live)} of 10 recovered" in (folder / "REPORT.md").read_text()
    assert data["headline"].startswith("Round 2 is the final round.")


def test_every_recording_is_a_finished_real_run_with_its_evidence() -> None:
    found = site.recordings()
    assert found and any(r["changed_after_skeptic"] for r in found)
    for rec in found:
        kinds = {e["kind"] for e in rec["events"]}
        assert {"plan", "check", "findings", "challenge", "final"} <= kinds
        cited = {i for e in rec["events"] if e["kind"] == "check" for i in [e["evidence_id"]]}
        assert cited <= set(rec["evidence"])
        assert rec["scored"]["rows"] and "ANTHROPIC" not in json.dumps(rec)


def test_the_static_site_has_no_way_to_act_and_nothing_secret(tmp_path: Path) -> None:
    out = site.build_site(tmp_path / "site")
    assert site.check_site(out) == []
    assert {p.name for p in out.iterdir()} == {"index.html", "style.css", "app.js", "data.js"}
    text = (out / "data.js").read_text()
    assert '"live": false' in text and '"token": ""' in text
    assert "lab/answers" not in text


def test_the_site_check_catches_what_it_should(tmp_path: Path) -> None:
    out = site.build_site(tmp_path / "site")
    (out / "app.js").write_text((out / "app.js").read_text() + "\nfetch('/api/live/approve', {method: 'POST'});\n")
    (out / "extra.js").write_text("x")
    found = " ".join(site.check_site(out))
    assert "/api/" in found and "fetch" in found and "unexpected files" in found


@pytest.mark.parametrize("name", ["index.html", "app.js", "live.js", "style.css"])
def test_the_pages_load_nothing_from_the_internet_and_build_no_html_from_text(name: str) -> None:
    text = (STATIC / name).read_text(encoding="utf-8")
    assert not re.search(r"https?://|@import|url\(", text.replace("http://www.w3.org/2000/svg", ""))
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert banned not in text


def test_the_pages_have_keyboard_and_phone_support() -> None:
    page, css, app = ((STATIC / n).read_text() for n in ("index.html", "style.css", "app.js"))
    assert 'class="skip"' in page and 'lang="en"' in page and 'name="viewport"' in page
    assert "max-width:820px" in css and ":focus-visible" in css and "prefers-reduced-motion" in css
    assert "keydown" in app and "aria-live" in app and "aria-current" in app


class FakeDesk:
    def __init__(self) -> None:
        self.approved: list[str] = []
        self.gate = type("G", (), {"audit": type("A", (), {"add": lambda *a, **k: None})()})()


class FakeLive:
    def __init__(self) -> None:
        self.desk = FakeDesk()
        self.started = 0

    def state(self) -> dict[str, Any]:
        return {"app": {"name": "x", "title": "the x", "start": "", "break": ""}, "health": {"reachable": False}, "series": [], "incident": None, "events": [], "evidence": {}}

    def incident_id(self) -> str:
        return "inc-test"

    def start(self) -> None:
        self.started += 1

    def approve(self, proposal: str) -> None:
        self.desk.approved.append(proposal)

    def reject(self, proposal: str, reason: str) -> None:
        raise server.gates.Refused("please give a short reason")


@pytest.fixture
def running():
    live = FakeLive()
    httpd, token = server.make_server(live, 0)  # type: ignore[arg-type]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield live, token, f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def fetch(url: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, bytes, Any]:
    request = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def test_the_server_serves_only_its_own_pages_with_a_strict_policy(running) -> None:
    _, _, base = running
    status, body, headers = fetch(base + "/")
    assert status == 200 and b"AI Incident Team" in body and "default-src 'none'" in headers["Content-Security-Policy"]
    assert fetch(base + "/live.js")[0] == 200 and fetch(base + "/data.js")[0] == 200
    for path in ("/../run.py", "/.env", "/lab/results/scores.json", "/static/../run.py", "/%2e%2e/run.py"):
        assert fetch(base + path)[0] == 404


def test_other_websites_and_other_host_names_are_refused(running) -> None:
    live, token, base = running
    assert fetch(base + "/api/live", headers={"Host": "evil.example"})[0] == 403
    status, _, _ = fetch(base + "/api/live/approve", {"token": token, "proposal": "p"}, {"Origin": "http://evil.example"})
    assert status == 403 and live.desk.approved == []


def test_a_decision_needs_the_page_token_and_is_passed_on_once(running) -> None:
    live, token, base = running
    assert fetch(base + "/api/live/approve", {"token": "wrong", "proposal": "p"})[0] == 403
    assert fetch(base + "/api/live/approve", {"proposal": "p"})[0] == 403
    assert live.desk.approved == []
    assert fetch(base + "/api/live/approve", {"token": token, "proposal": "p1"})[0] == 200
    assert live.desk.approved == ["p1"]
    status, body, _ = fetch(base + "/api/live/reject", {"token": token, "proposal": "p1", "reason": ""})
    assert status == 409 and b"short reason" in body
    assert fetch(base + "/api/live/start", {"token": token})[0] == 200 and live.started == 1


def test_interview_questions_are_fifteen_and_follow_the_saved_results() -> None:
    text = interview.TARGET.read_text(encoding="utf-8")
    assert text == interview.render(), "INTERVIEW.md is out of date: run python run.py interview"
    assert len(re.findall(r"^## \d+\. ", text, re.M)) == 15 and "{{" not in text
    for needed in ("Skeptic", "leak", "30 incidents", "larger scale"):
        assert needed.lower() in text.lower()
    with pytest.raises(ValueError):
        interview.render("{{a_number_nobody_calculated}}")


def test_the_readme_block_is_the_one_the_writer_makes() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    block = text[text.index(readme.START):text.index(readme.END) + len(readme.END)]
    assert block == readme.build(), "README block is out of date: run python run.py readme (never edit it by hand)"
    assert text.index(readme.START) < text.index("## What it does")


def init_repo(path: Path) -> None:
    for command in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        subprocess.run(["git", *command], cwd=path, check=True)


def commit(path: Path, name: str, text: str) -> None:
    (path / name).parent.mkdir(parents=True, exist_ok=True)
    (path / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "c"], cwd=path, check=True)


def test_the_secret_scan_finds_a_key_that_was_added_and_later_deleted(tmp_path: Path) -> None:
    init_repo(tmp_path)
    commit(tmp_path, "a.py", "x = 1\n")
    fake_key = "sk-ant-" + "a1B2c3D4e5F6g7H8i9J0k1L2"
    commit(tmp_path, "b.py", f'KEY = "{fake_key}"\n')
    commit(tmp_path, "b.py", "KEY = None\n")  # deleted again, but still in the history
    commits, problems = secretscan.scan(tmp_path)
    assert commits == 3 and any("Anthropic key in b.py" in p for p in problems)
    assert fake_key not in " ".join(problems)  # the secret itself is never printed


def test_the_secret_scan_finds_env_files_and_values_from_your_env(tmp_path: Path) -> None:
    init_repo(tmp_path)
    (tmp_path / ".env").write_text("AI_API_KEY=correct-horse-battery\nPORT=8000\n")
    commit(tmp_path, "notes.txt", "my password is correct-horse-battery\n")
    _, problems = secretscan.scan(tmp_path)
    assert any("AI_API_KEY" in p for p in problems) and "correct-horse-battery" not in " ".join(problems)
    subprocess.run(["git", "add", "-f", ".env"], cwd=tmp_path, check=True)
    commit(tmp_path, "more.txt", "x\n")
    assert any("must never be committed" in p for p in secretscan.scan(tmp_path)[1])


def test_a_clean_history_reports_nothing(tmp_path: Path) -> None:
    init_repo(tmp_path)
    commit(tmp_path, "a.py", "print('hello')\n")
    assert secretscan.scan(tmp_path) == (1, [])


def test_pages_never_set_a_style_attribute_from_text():
    """The page policy blocks style="..." attributes; styles must be set through the style object."""
    for name in ("app.js", "live.js"):
        text = (STATIC / name).read_text()
        assert not re.search(r'style:\s*"', text), name


def test_the_live_graph_breaks_lines_at_gaps_and_missing_numbers():
    text = (STATIC / "live.js").read_text()
    assert "GAP" in text and "s[idx] == null" in text
