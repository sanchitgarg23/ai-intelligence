"""Records everything an investigator may look at, so it can be read again later, unchanged.

The same data feeds live investigations and saved ones: a live investigation simply records first.
"""
import json
import shutil
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools import stack

SNAPSHOTS = stack.ROOT / "snapshots"
SERVICES = ("shop", "inventory", "payments")
# The shop and what it depends on. The load generator and monitoring are not part of the shop.
COMPONENTS = ("shop", "inventory", "payments", "provider-primary", "provider-backup", "postgres", "redis")
HISTORY_SECONDS = 600
STEP_SECONDS = 2

# Name an investigator uses -> the Prometheus query behind it (one series per service).
METRICS = {
    "success_rate": 'sum(rate(checkouts_total{outcome="success"}[15s])) / sum(rate(checkouts_total{outcome=~"success|failure"}[15s]))',
    "checkout_p95_seconds": "histogram_quantile(0.95, sum by (le) (rate(checkout_duration_seconds_bucket[15s])))",
    "checkouts_per_second": "sum(rate(checkouts_total[15s]))",
    "requests_per_second": "sum by (service) (rate(http_requests_total[15s]))",
    "errors_per_second": 'sum by (service) (rate(http_requests_total{status=~"5.."}[15s]))',
    "response_p95_seconds": "histogram_quantile(0.95, sum by (service, le) (rate(http_request_duration_seconds_bucket[15s])))",
    "db_pool_in_use": "db_pool_in_use",
    "db_pool_max": "db_pool_max",
    "db_connections": "db_connections",
    "db_lock_waits": "db_lock_waits",
    "redis_up": "redis_up",
    "stock_failures_per_second": "sum by (service) (rate(stock_failures_total[15s]))",
    "payment_failures_per_second": "sum by (service) (rate(payment_failures_total[15s]))",
    "cpu_cores_used": "rate(process_cpu_seconds_total[15s])",
    "memory_megabytes": "process_resident_memory_bytes / 1048576",
    "service_reachable": "up",
}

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


def iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="milliseconds")


def epoch(text: str) -> float:
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()


def read_metrics(start: float, end: float) -> dict[str, Any]:
    port = stack.env_value("PROMETHEUS_PORT", "9090")
    found: dict[str, Any] = {}
    for name, query in METRICS.items():
        arguments = urllib.parse.urlencode({"query": query, "start": start, "end": end, "step": STEP_SECONDS})
        with urllib.request.urlopen(f"http://localhost:{port}/api/v1/query_range?{arguments}", timeout=15) as response:
            result = json.load(response)["data"]["result"]
        found[name] = {}
        for series in result:
            service = series["metric"].get("service", "all")
            if service in ("loadgen", "monitor"):
                continue
            found[name][service] = [[round(t, 1), round(float(v), 4)] for t, v in series["values"] if v != "NaN"]
    return found


def read_health() -> dict[str, Any]:
    ids = stack.compose("ps", "--all", "--quiet", quiet=True).split()
    inspected = json.loads(subprocess.run(["docker", "inspect", *ids], capture_output=True, text=True,
                                          check=True).stdout)
    health = {}
    for container in inspected:
        name = container["Config"]["Labels"].get("com.docker.compose.service", "")
        if name in COMPONENTS:
            state = container["State"]
            health[name] = {"state": state["Status"], "health_check": state.get("Health", {}).get("Status"),
                            "killed_for_memory": state.get("OOMKilled", False), "exit_code": state.get("ExitCode"),
                            "started_at": state.get("StartedAt", "")[:23] + "Z"}
    return health


def read_logs(since: str) -> list[dict[str, Any]]:
    lines = []
    for file in (stack.DATA / "logs").glob("*.jsonl*"):
        for text in file.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                line = json.loads(text)
            except ValueError:
                continue
            if isinstance(line, dict) and line.get("time", "") >= since:
                lines.append(line)
    return sorted(lines, key=lambda line: (line["time"], line["service"], line["message"]))


def find_incident(incident_id: str | None) -> dict[str, Any]:
    incidents = stack.status()["incidents"]
    for incident in incidents:
        if incident["id"] == incident_id or (incident_id is None and incident["status"] == "open"):
            return incident
    raise ValueError(f"the running shop has no incident {incident_id or 'that is open'}")


def capture(incident_id: str | None = None, name: str | None = None) -> Path:
    """Write snapshots/<incident id>/ from the running shop."""
    return record(find_incident(incident_id), name)


def record(incident: dict[str, Any], name: str | None = None) -> Path:
    """Write the snapshot of an incident that may or may not come from the monitor."""
    target = SNAPSHOTS / (name or incident["id"])
    if target.exists():
        return target
    end = datetime.now(timezone.utc).timestamp()
    start = epoch(incident["started_at"]) - HISTORY_SECONDS
    temporary = SNAPSHOTS / f".{target.name}"
    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir(parents=True)

    def save(name: str, value: Any) -> None:
        (temporary / name).write_text(json.dumps(value), encoding="utf-8")

    save("incident.json", {k: incident[k] for k in ("id", "started_at", "alerted_at", "symptoms")}
         | {"captured_at": iso(end)})
    save("db_activity.json", json.loads(stack.psql(DB_ACTIVITY)))
    save("health.json", read_health())
    save("metrics.json", read_metrics(start, end))
    save("releases.json", stack.LOG.all())
    with (temporary / "logs.jsonl").open("w", encoding="utf-8") as handle:
        for line in read_logs(iso(start)):
            handle.write(json.dumps(line) + "\n")
    for service in SERVICES:
        shutil.copytree(stack.REPO / service, temporary / "source" / service,
                        ignore=shutil.ignore_patterns("__pycache__"))
    temporary.replace(target)
    return target


class Snapshot:
    """Read-only view of one recorded incident."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder.resolve()
        if not (self.folder / "incident.json").exists():
            raise ValueError(f"no snapshot in {folder.name}")
        self.incident = self._load("incident.json")
        self.metrics = self._load("metrics.json")
        self.releases = self._load("releases.json")
        self.db_activity = self._load("db_activity.json")
        self.health = self._load("health.json")
        with (self.folder / "logs.jsonl").open(encoding="utf-8") as handle:
            self.logs = [json.loads(line) for line in handle]

    def _load(self, name: str) -> Any:
        return json.loads((self.folder / name).read_text(encoding="utf-8"))

    def source_files(self, service: str) -> list[str]:
        if service not in SERVICES:
            raise PermissionError(f"not a shop service: {service}")
        root = self.folder / "source" / service
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())

    def source(self, service: str, file: str) -> str:
        # Only names that are in the list can be opened, so no path can lead anywhere else.
        if file not in self.source_files(service):
            raise PermissionError(f"not a source file of a shop service: {service}/{file}")
        return (self.folder / "source" / service / file).read_text(encoding="utf-8", errors="replace")


def load(incident_id: str) -> Snapshot:
    if not incident_id.replace("-", "").isalnum():
        raise ValueError(f"not an incident id: {incident_id!r}")
    return Snapshot(SNAPSHOTS / incident_id)
