"""Records a running shop into a snapshot folder: logs, numbers, releases, health, database and code."""
import json
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from connectors.spec import AppSpec
from investigation.snapshot import iso
from tools import stack
from tools.project import ROOT, env_value

DB_ACTIVITY = """
SELECT json_build_object(
 'sessions', (SELECT coalesce(json_agg(s), '[]') FROM (
    SELECT pid, state, wait_event_type, application_name,
           round(extract(epoch FROM now() - xact_start)) AS transaction_seconds,
           pg_blocking_pids(pid) AS blocked_by, left(query, 160) AS last_query
    FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()
    ORDER BY xact_start NULLS LAST) s),
 'table_locks', (SELECT coalesce(json_agg(l), '[]') FROM (
    SELECT c.relname AS "table", k.mode, k.granted, count(*) AS holders
    FROM pg_locks k JOIN pg_class c ON c.oid = k.relation JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relkind = 'r' AND k.pid <> pg_backend_pid()
    GROUP BY 1, 2, 3) l))
"""


def read_metrics(spec: AppSpec, start: float, end: float) -> dict[str, Any]:
    port = env_value(spec.locations["prometheus_port_variable"], spec.locations["prometheus_default_port"])
    found: dict[str, Any] = {}
    for name, query in spec.metrics.items():
        arguments = urllib.parse.urlencode(
            {"query": query, "start": start, "end": end, "step": spec.metric_step_seconds})
        with urllib.request.urlopen(f"http://localhost:{port}/api/v1/query_range?{arguments}", timeout=15) as response:
            result = json.load(response)["data"]["result"]
        found[name] = {}
        for series in result:
            service = series["metric"].get("service", "all")
            if service in ("loadgen", "monitor"):
                continue
            found[name][service] = [[round(t, 1), round(float(v), 4)] for t, v in series["values"] if v != "NaN"]
    return found


def read_health(spec: AppSpec) -> dict[str, Any]:
    ids = stack.compose("ps", "--all", "--quiet", quiet=True).split()
    inspected = json.loads(subprocess.run(["docker", "inspect", *ids], capture_output=True, text=True,
                                          check=True).stdout)
    health = {}
    for container in inspected:
        name = container["Config"]["Labels"].get("com.docker.compose.service", "")
        if name in spec.components:
            state = container["State"]
            health[name] = {"state": state["Status"], "health_check": state.get("Health", {}).get("Status"),
                            "killed_for_memory": state.get("OOMKilled", False), "exit_code": state.get("ExitCode"),
                            "started_at": state.get("StartedAt", "")[:23] + "Z"}
    return health


def read_logs(spec: AppSpec, since: str) -> list[dict[str, Any]]:
    lines = []
    for file in (ROOT / spec.locations["logs"]).glob("*.jsonl*"):
        for text in file.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                line = json.loads(text)
            except ValueError:
                continue
            if isinstance(line, dict) and line.get("time", "") >= since:
                lines.append(line)
    return sorted(lines, key=lambda line: (line["time"], line["service"], line["message"]))


def capture(spec: AppSpec, folder: Path, start: float, end: float) -> None:
    def save(name: str, value: Any) -> None:
        (folder / name).write_text(json.dumps(value), encoding="utf-8")

    save("db_activity.json", json.loads(stack.psql(DB_ACTIVITY)))
    save("health.json", read_health(spec))
    save("metrics.json", read_metrics(spec, start, end))
    save("releases.json", stack.LOG.all())
    with (folder / "logs.jsonl").open("w", encoding="utf-8") as handle:
        for line in read_logs(spec, iso(start)):
            handle.write(json.dumps(line) + "\n")
    for service in spec.source_services:
        shutil.copytree(ROOT / spec.locations["source"] / service, folder / "source" / service,
                        ignore=shutil.ignore_patterns("__pycache__"))
