"""Records the 10 practice incidents, lets the agent investigate each, and prints the honest table."""
import json
from typing import Any

from investigation import runner, snapshot
from investigation.ai import setting
from lab import incident, leaks, score
from lab.plan import group

INDEX = snapshot.SNAPSHOTS / "practice.json"  # scenario -> incident id (the id says nothing about the fault)


def recorded() -> dict[str, str]:
    index = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    return {k: v for k, v in index.items() if (snapshot.SNAPSHOTS / v / "incident.json").exists()}


def capture_all() -> None:
    import time
    scenarios = group("practice")
    for number, s in enumerate(scenarios, 1):
        key = f"{s.fault_id}-{s.version}"
        if key in recorded():
            continue
        print(f"Recording practice incident {number} of {len(scenarios)} (4 to 7 minutes)...", flush=True)
        answer = incident.create(s, lambda _: None)
        time.sleep(20)  # let some evidence collect after the alert
        folder = snapshot.capture(answer["incident_id"])
        if problems := leaks.scan_files(folder, "snapshot"):
            raise RuntimeError(f"the snapshot gives the answer away: {problems[:3]}")
        index = recorded() | {key: answer["incident_id"]}
        INDEX.write_text(json.dumps(index, indent=2))


def investigate_all(number: int = 1, mode: str = "single") -> str:
    ids = sorted(recorded().values())  # by random id, so the order says nothing about the fault
    rows: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    for position, incident_id in enumerate(ids, 1):
        print(f"Investigating {incident_id} ({position} of {len(ids)})...", flush=True)
        _, result = runner.run(incident_id, mode, number)
        rows.append(score.score(result))
        results.append(result)
    text = f"Model: {setting('AI_MODEL')}. Mode: {mode}. Practice incidents only.\n\n{score.table(rows)}"
    if mode == "team":
        text += "\n\nSkeptic, per incident:\n" + "\n".join(
            f"- {r['incident_id']}: first leader {r['first_leader']}; verdicts "
            f"{', '.join(v['verdict'] for v in r['skeptic']) or 'none'}; final {r['root_cause_category']} / "
            f"{r['affected_service']}{' (CHANGED)' if r['changed_after_skeptic'] else ''}"
            f"{'; missing: ' + str(len(r['missing_parts'])) if r['missing_parts'] else ''}" for r in results)
    (runner.RUNS / f"practice-table-{mode}-{number}.md").write_text(text + "\n", encoding="utf-8")
    return text
