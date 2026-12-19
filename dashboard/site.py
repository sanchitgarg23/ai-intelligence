"""Builds the pages: the static site (Replay and Results only) and the data the local server shows."""
import json
import re
import shutil
from pathlib import Path
from typing import Any

from dashboard import recording, results
from tools import stack

STATIC = stack.ROOT / "dashboard" / "static"
RECORDINGS = results.RESULTS / "recordings"
SITE_FILES = ("index.html", "style.css", "app.js")   # live.js is left out of the static site on purpose
DEFAULT_OUT = stack.ROOT / "site"
# Nothing in a static site may be able to run an action or hold a secret.
FORBIDDEN = (r"\.env\b", r"ANTHROPIC", r"api[_-]?key", r"sk-ant", r"gsk_", r"ghp_", r"lab/answers", r"/api/", r"fetch\(", r"XMLHttpRequest", r"WebSocket",
             r"live\.js", r"/approve", r"/reject", r"innerHTML", r"outerHTML", r"insertAdjacentHTML", r"document\.write", r"\beval\(",
             r"new Function", r"https?://")


def recordings() -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECORDINGS.glob("*.json"))]


def data(live: bool, token: str = "") -> dict[str, Any]:
    return {"live": live, "liveScript": "live.js" if live else "", "token": token, "results": results.build(), "recordings": recordings()}


def data_js(live: bool, token: str = "") -> str:
    return "window.SITE = " + json.dumps(data(live, token)) + ";\n"


def record(incident_id: str, round_key: str = "round2") -> Path:
    """Saves one finished team investigation as a recording, with its saved scores for the end of the playback."""
    label, folder = results.ROUNDS[round_key]
    run_folder = stack.ROOT / "runs" / ("eval-v2" if round_key == "round2" else "eval") / "team" / incident_id
    rows = [r for r in results.rows_of(folder) if r["incident"] == incident_id]
    if not rows:
        raise ValueError(f"{incident_id} is not in the saved {label} scores")
    scored = {"round": label, "truth": rows[0]["truth"], "rows": [
        {"name": results.readme.NAMES[r["method"]], "said": r["said"], "strict": r["cause_right"],
         "second": r["cause_right_second"]} for r in rows]}
    made = recording.build(run_folder, scored)
    made["title"] = "the Skeptic changed the answer" if made["changed_after_skeptic"] else "the team's investigation"
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    target = RECORDINGS / f"{incident_id}-team.json"
    target.write_text(json.dumps(made, indent=1), encoding="utf-8")
    return target


def build_site(out: Path = DEFAULT_OUT) -> Path:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for name in SITE_FILES:
        shutil.copy(STATIC / name, out / name)
    (out / "data.js").write_text(data_js(live=False), encoding="utf-8")
    return out


def check_site(out: Path = DEFAULT_OUT) -> list[str]:
    """Problems found in a built static site. An empty list means it is safe to put on free hosting."""
    problems = []
    names = {p.name for p in out.rglob("*") if p.is_file()}
    if names != set(SITE_FILES) | {"data.js"}:
        problems.append(f"unexpected files: {sorted(names ^ (set(SITE_FILES) | {'data.js'}))}")
    for name in sorted(names):
        text = (out / name).read_text(encoding="utf-8", errors="replace")
        for pattern in FORBIDDEN:
            if name == "data.js" and pattern in (r"/approve", r"/reject", r"https?://", r"live\.js", r"/api/", r"innerHTML", r"fetch\("):
                continue  # the recorded text may mention these words; it is never run as code
            if re.search(pattern, text, re.I if pattern.islower() else 0):
                problems.append(f"{name} contains {pattern!r}")
    data_text = (out / "data.js").read_text(encoding="utf-8")
    if '"token": ""' not in data_text or '"live": false' not in data_text:
        problems.append("data.js is not marked as a static copy without a token")
    return problems
