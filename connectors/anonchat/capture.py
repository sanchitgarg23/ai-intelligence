"""Records the running copy into a snapshot folder: logs, numbers, releases, health and code. Reads only."""
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from connectors.anonchat import releases
from connectors.anonchat.paths import compose, lab_dir
from connectors.spec import AppSpec
from tools.project import env_value

SECTION_CHARS = 2600  # one section of a long file fits in one tool result


def prometheus(spec: AppSpec, path: str, arguments: dict[str, Any]) -> list[dict[str, Any]]:
    port = env_value(spec.locations["prometheus_port_variable"], spec.locations["prometheus_default_port"])
    url = f"http://localhost:{port}/api/v1/{path}?{urllib.parse.urlencode(arguments)}"
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)["data"]["result"]


def read_metrics(spec: AppSpec, start: float, end: float) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for name, query in spec.metrics.items():
        found[name] = {}
        for series in prometheus(spec, "query_range", {"query": query, "start": start, "end": end,
                                                       "step": spec.metric_step_seconds}):
            label = series["metric"].get("service") or series["metric"].get("dependency") or "all"
            found[name][label] = [[round(t, 1), round(float(v), 4)] for t, v in series["values"] if v != "NaN"]
    return found


def read_health(spec: AppSpec) -> dict[str, Any]:
    ids = compose(spec, "ps", "--all", "--quiet").split()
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
    for file in (lab_dir(spec) / "app" / spec.locations["logs"]).glob("*.jsonl"):
        for text in file.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                line = json.loads(text)
            except ValueError:
                continue
            if isinstance(line, dict) and line.get("time", "") >= since:
                lines.append(line)
    return sorted(lines, key=lambda line: (line["time"], line["service"], line["message"]))


def sections(text: str) -> list[tuple[int, int, str]]:
    """(first line, last line, text) pieces, each small enough to be read whole."""
    found: list[tuple[int, int, str]] = []
    first, piece = 1, ""
    lines = text.splitlines(keepends=True)
    for number, line in enumerate(lines, 1):
        if piece and len(json.dumps(piece + line)) > SECTION_CHARS:
            found.append((first, number - 1, piece))
            first, piece = number, ""
        piece += line
    found.append((first, len(lines), piece))
    return found


def copy_source(spec: AppSpec, folder: Path) -> None:
    for service in spec.source_services:
        target = folder / "source" / service
        target.mkdir(parents=True)
        for name in releases.paths(service):
            path = lab_dir(spec) / "app" / name
            parts = sections(path.read_text(encoding="utf-8"))
            for first, last, text in parts:
                label = path.name if len(parts) == 1 else f"{path.stem}.lines-{first:04d}-{last:04d}{path.suffix}"
                (target / label).write_text(text, encoding="utf-8")


def capture(spec: AppSpec, folder: Path, start: float, end: float, since: str) -> None:
    def save(name: str, value: Any) -> None:
        (folder / name).write_text(json.dumps(value), encoding="utf-8")

    save("health.json", read_health(spec))
    save("metrics.json", read_metrics(spec, start, end))
    save("releases.json", releases.all_releases(spec))
    with (folder / "logs.jsonl").open("w", encoding="utf-8") as handle:
        for line in read_logs(spec, since):
            handle.write(json.dumps(line) + "\n")
    copy_source(spec, folder)
