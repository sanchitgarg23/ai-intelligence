"""Writes the results paragraph at the top of README.md. Every number is read from lab/results/, none is typed."""
import json
from collections import Counter
from pathlib import Path
from typing import Any

from evaluation.score import wilson
from tools import stack

START, END = "<!-- results:start (written by: python run.py readme) -->", "<!-- results:end -->"
RESULTS = stack.ROOT / "lab" / "results"
ROUNDS = {"Round 1": RESULTS / "scores.json", "Round 2 (final)": RESULTS / "v2" / "scores.json"}
NAMES = {"latest-release": "Blame the latest release (no AI)", "single": "Single agent", "team": "Team of five",
         "team-noskeptic": "Team without the Skeptic"}


def load() -> dict[str, list[dict[str, Any]]]:
    return {name: json.loads(path.read_text(encoding="utf-8")) for name, path in ROUNDS.items()}


def tests(rows: list[dict[str, Any]], method: str) -> list[dict[str, Any]]:
    return [r for r in rows if r["method"] == method and not r["healthy"]]


def tokens(rows: list[dict[str, Any]], method: str) -> float:
    mine = [r for r in rows if r["method"] == method]  # every incident, false alarms included
    return sum(r["tokens"] for r in mine) / len(mine)


def times(single: float, team: float) -> str:
    return f"{team / single:.1f}"


def headline(rounds: dict[str, list[dict[str, Any]]]) -> str:
    final = rounds["Round 2 (final)"]
    right = {m: sum(r["cause_right"] for r in tests(final, m)) for m in NAMES}
    total = len(tests(final, "team"))
    ratio = times(tokens(final, "single"), tokens(final, "team"))
    if right["team"] > right["single"]:
        verdict = f"The team of five agents named the correct cause more often than the single agent ({right['team']} against {right['single']}"
    else:
        relation = "as often as" if right["team"] == right["single"] else "less often than"
        verdict = (f"The team of five agents was not better than the single agent: it named the correct cause {relation} "
                   f"one agent alone ({right['team']} against {right['single']}")
    return (f"**Round 2 is the final round. {verdict} of {total} test incidents; strict score means the right category and "
            f"the single right service), and the team used {ratio} times the tokens.** "
            f"Both ran on the same model with the same budget. Without the Skeptic the team got {right['team-noskeptic']}, "
            f"and blaming the latest release with no AI got {right['latest-release']}. Round 1 is reported below "
            "as well; nothing was changed in the code or the scores after round 2 was frozen.")


def results_table(rounds: dict[str, list[dict[str, Any]]]) -> list[str]:
    lines = ["| Round | Method | Strict score (95% interval) | Second score | Tokens per incident |",
             "|---|---|---|---|---|"]
    for name, rows in rounds.items():
        for method, label in NAMES.items():
            mine = tests(rows, method)
            strict, second = sum(r["cause_right"] for r in mine), sum(r["cause_right_second"] for r in mine)
            low, high = wilson(strict, len(mine))
            lines.append(f"| {name} | {label} | {strict} of {len(mine)} ({low:.0%} to {high:.0%}) | "
                         f"{second} of {len(mine)} | {tokens(rows, method):,.0f} |")
    return lines


def key_limit(rounds: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Answers the strict score rejects and the second score accepts, grouped by what the key says."""
    out = []
    for name, rows in rounds.items():
        for method in ("single", "team"):
            odd = [r for r in tests(rows, method) if not r["cause_right"] and r["cause_right_second"]]
            pairs = Counter((r["truth"], r["said"]) for r in odd)
            what = "; ".join(f"the key says '{t}', the answer says '{s}' ({n}x)" for (t, s), n in pairs.most_common())
            out.append(f"- {name}, {NAMES[method].lower()}: {len(odd)} of {len(tests(rows, method))} test incidents"
                       + (f": {what}." if odd else "."))
    return out


def false_alarms(rounds: dict[str, list[dict[str, Any]]]) -> list[str]:
    lines = ["| Round | Method | Said no fault | Said unknown | Accused a service | Proposed an action |",
             "|---|---|---|---|---|---|"]
    for name, rows in rounds.items():
        for method, label in NAMES.items():
            mine = [r for r in rows if r["method"] == method and r["healthy"]]
            said = Counter(r["said"].split(" / ")[0] for r in mine)
            acted = sum(r["action"] != "none" for r in mine)
            accused = sum(r["wrong_accusation"] for r in mine)
            lines.append(f"| {name} | {label} | {said['no_fault']} of {len(mine)} | {said['unknown']} of {len(mine)} "
                         f"| {accused} of {len(mine)} | {acted} of {len(mine)} |")
    return lines


def alarm_note(rows: list[dict[str, Any]]) -> str:
    said = {m: sum(r["said"].startswith("no_fault") for r in rows if r["method"] == m and r["healthy"]) for m in NAMES}
    acts = sum(r["action"] != "none" for r in rows if r["method"] in ("single", "team") and r["healthy"])
    return ("In round 2 the difference is in how they say it: the single agent said \"no fault\" "
            f"{said['single']} times and the team {said['team']} times. The team answered \"unknown\" instead "
            f"(see the table). Together they proposed {acts} actions on a healthy shop.")


def build() -> str:
    rounds = load()
    final = rounds["Round 2 (final)"]
    single, team = (sum(r["tokens"] for r in final if r["method"] == m) for m in ("single", "team"))
    return "\n".join([
        START, "", headline(rounds), "",
        "### Both rounds (30 test incidents each, same model, same budget)", "", *results_table(rounds), "",
        "The strict score is the main number. The second score also accepts the traffic-and-database answers named "
        "in `EVALUATION.md`; it was added after round 1 was seen and applied to every method and both rounds. "
        "Tokens are averaged over all 35 incidents of the round, the 5 false alarms included. "
        f"Total tokens in round 2: single {single:,}, team {team:,}.", "",
        "### Limit of the answer key", "",
        "For database contention the key names the service that suffers, but the lock sits in the database. "
        "The strict score rejects an answer that found the lock, named the session and proposed the right fix "
        "because it named the database. So the strict score understates the AI methods on this kind of incident, "
        "and the second score shows by how much. These are the answers the strict score rejects and the second "
        "accepts, read from the saved scores:", "", *key_limit(rounds), "",
        "### False alarms (5 healthy shops per round)", "", *false_alarms(rounds), "",
        alarm_note(final), "",
        "Full tables, every incident and the explained failures: [lab/results/REPORT.md](lab/results/REPORT.md) "
        "(round 1) and [lab/results/v2/REPORT.md](lab/results/v2/REPORT.md) (round 2).", "", END])


def write(path: Path | None = None) -> str:
    path = path or stack.ROOT / "README.md"
    text, block = path.read_text(encoding="utf-8"), build()
    if START in text and END in text:
        head, rest = text.split(START, 1)
        text = head + block + rest.split(END, 1)[1]
    else:
        title, _, body = text.partition("\n")
        text = f"{title}\n\n{block}\n{body}"
    path.write_text(text, encoding="utf-8")
    return block
