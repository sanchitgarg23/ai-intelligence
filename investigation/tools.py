"""The read-only tools an agent can call. Every result gets an evidence id and is saved."""
import json
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import connectors
from connectors import TOOL_PART, AppSpec, NotAvailable
from investigation.snapshot import Snapshot, epoch, iso

MAX_RESULT_CHARS = 3500
LEVELS = ("INFO", "WARNING", "ERROR")


def _text(description: str, **extra: Any) -> dict[str, Any]:
    return {"type": "string", "description": description} | extra


def _tool(name: str, description: str, properties: dict[str, Any], required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(required),
                       "additionalProperties": False}}}


TIMES = {"start": _text("ISO time, optional"), "end": _text("ISO time, optional")}

def definitions(spec: AppSpec | None = None) -> dict[str, dict[str, Any]]:
    """The tool list an agent is offered. Names and descriptions of the app come from its app.yaml."""
    spec = spec or connectors.active().spec
    return {d["function"]["name"]: d for d in (
        _tool("search_logs", f"Search {spec.title}'s logs. Returns counts by message and a few sample lines.",
              {"service": _text("service name, optional", enum=list(spec.log_services)),
               "level": _text("optional", enum=list(LEVELS)), "text": _text("words to look for, optional")} | TIMES),
        _tool("query_metric", "A metric before the incident and during it.",
              {"name": _text("metric", enum=list(spec.metrics)), "service": _text("optional service")} | TIMES,
              ("name",)),
        _tool("list_releases", "Releases (deployments and rollbacks), oldest first.", dict(TIMES)),
        _tool("get_release_diff", "The code change of one release.",
              {"release_id": _text(f"for example {spec.release_example}")}, ("release_id",)),
        _tool("read_source", f"Read a source file of a {spec.service_noun}. Leave file empty to list files.",
              {"service": _text("service", enum=list(spec.source_services)),
               "file": _text("file name, optional")}, ("service",)),
        _tool("get_db_activity", "Database sessions, locks and long transactions at the time of the incident.", {}),
        _tool("get_service_health", "Whether each component is running, at the time of the incident.", {}),
    )}


TOOL_NAMES = tuple(TOOL_PART)  # the same for every app; each name needs one part of the connector


def __getattr__(name: str) -> Any:
    if name == "DEFINITIONS":  # for the app chosen with --app
        return definitions()
    raise AttributeError(name)


def error_text(error: str, limit: int = 300) -> str:
    """The part of a long error that says what went wrong.

    A Python traceback ends with it. A stack with "at ..." frames (Node.js, Java, .NET) starts with it, and
    Java names deeper causes further down."""
    if not re.search(r"\n\s+at ", error):
        return error[-limit:]
    lines = error.splitlines()
    first = next(n for n, line in enumerate(lines) if line.lstrip().startswith("at "))
    causes = [line for line in lines[first:] if line.startswith("Caused by:")]
    rest = [line for line in lines[first:] if line not in causes]
    return "\n".join(lines[:first] + causes + rest)[:limit]


def shorten(line: dict[str, Any]) -> dict[str, Any]:
    keep = {k: v for k, v in line.items() if k not in ("release_id",) and v is not None}
    if "error" in keep:
        keep["error"] = error_text(str(keep["error"]))
    if "request_id" in keep:
        keep["request_id"] = keep["request_id"][:8]
    return keep


class Toolbox:
    """The tools of one investigation. `allowed` limits which of them may be used.

    Every tool reads through `snapshot.reading`, the connector's view of the recorded incident."""

    def __init__(self, snapshot: Snapshot, evidence_dir: Path, allowed: tuple[str, ...] | None = None,
                 prefix: str = "E") -> None:
        self.snapshot = snapshot
        self.reading = snapshot.reading
        self.app = snapshot.app
        self.definitions_by_name = definitions(self.app.spec)
        self.evidence_dir = evidence_dir
        self.allowed = tuple(self.definitions_by_name) if allowed is None else allowed
        self.prefix = prefix  # each agent of a team numbers its own evidence, so ids never clash
        self.evidence: dict[str, dict[str, Any]] = {}

    def definitions(self) -> list[dict[str, Any]]:
        return [self.definitions_by_name[name] for name in self.allowed]

    def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, str]:
        """Run a tool. Returns (evidence id, result text)."""
        try:
            if name not in self.allowed:
                raise PermissionError(f"there is no tool named {name!r} for you")
            known = self.definitions_by_name[name]["function"]["parameters"]["properties"]
            if unknown := set(arguments) - set(known):
                raise ValueError(f"unknown arguments: {', '.join(sorted(unknown))}")
            method: Callable[..., Any] = getattr(self, f"_{name}")
            try:
                if TOOL_PART[name] not in self.app.connector.parts:
                    raise NotAvailable(TOOL_PART[name])
                result = method(**{k: v for k, v in arguments.items() if v not in ("", None)})
            except NotAvailable as missing:  # saved as evidence, so the agent can cite what it could not check
                result = {"available": False, "part": missing.part, "message": str(missing)}
        except (ValueError, TypeError, KeyError, PermissionError) as error:
            return "", f"ERROR: {error}"
        text = json.dumps(result, separators=(",", ":"))
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...(cut: narrow your search)"
        evidence_id = f"{self.prefix}{len(self.evidence) + 1}"
        self.evidence[evidence_id] = {"id": evidence_id, "tool": name, "arguments": arguments, "result": text}
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        (self.evidence_dir / f"{evidence_id}.json").write_text(
            json.dumps(self.evidence[evidence_id], indent=2), encoding="utf-8")
        return evidence_id, text

    def _window(self, start: str | None, end: str | None) -> tuple[float, float]:
        return (epoch(start) if start else 0.0), (epoch(end) if end else float("inf"))

    def _search_logs(self, service: str | None = None, level: str | None = None, text: str | None = None,
                     start: str | None = None, end: str | None = None) -> dict[str, Any]:
        # Without a start time, look at the minutes around the incident, not all of history.
        low, high = self._window(start or iso(epoch(self.snapshot.incident["started_at"]) - 60), end)
        low_text, high_text = iso(low), iso(high) if high != float("inf") else "9999"
        found = [line for line in self.reading.logs()
                 if low_text <= line["time"] <= high_text
                 and (not service or line["service"] == service)
                 and (not level or line["level"] == level)
                 and (not text or text.lower() in json.dumps(line).lower())]
        groups = Counter((l["service"], l["level"], l["message"]) for l in found)
        ranked = sorted(groups.items(), key=lambda g: (g[0][1] == "INFO", -g[1], g[0]))[:10]
        # One example of each important message, newest first.
        samples = []
        for (svc, lvl, message), _ in ranked[:6]:
            samples.append(shorten(next(l for l in reversed(found)
                                        if (l["service"], l["level"], l["message"]) == (svc, lvl, message))))
        return {"matching_lines": len(found),
                "first": found[0]["time"] if found else None, "last": found[-1]["time"] if found else None,
                "by_message": [{"service": s, "level": l, "message": m[:120], "count": n} for (s, l, m), n in ranked],
                "examples": samples}

    def _query_metric(self, name: str, service: str | None = None, start: str | None = None,
                      end: str | None = None) -> dict[str, Any]:
        if name not in self.app.spec.metrics:
            raise ValueError(f"unknown metric; choose one of: {', '.join(self.app.spec.metrics)}")
        began = epoch(self.snapshot.incident["started_at"])
        low, high = self._window(start or iso(began - 15), end)
        series = self.reading.metrics(name)
        # Some numbers exist only for the app as a whole; naming a service must not hide them.
        if service and service != "all" and set(series) != {"all"}:
            series = {service: series[service]} if service in series else {}
        result: dict[str, Any] = {"metric": name, "incident_started": iso(began)}
        for label, points in sorted(series.items()):
            before = [v for t, v in points if began - 180 <= t <= began - 30]
            during = [(t, v) for t, v in points if low <= t <= high]
            entry: dict[str, Any] = {"before_average": round(sum(before) / len(before), 3) if before else None}
            if during:
                values = [v for _, v in during]
                step = max(1, len(during) // 8)
                entry |= {"during_min": min(values), "during_average": round(sum(values) / len(values), 3),
                          "during_max": max(values), "last": values[-1],
                          "trend": [[iso(t)[11:19], v] for t, v in during[::step]] if len(series) <= 3 else None}
            result[label] = {k: v for k, v in entry.items() if v is not None}
        if len(result) == 2:
            result["note"] = "no data for this metric and service"
        return result

    def _list_releases(self, start: str | None = None, end: str | None = None) -> dict[str, Any]:
        low, high = self._window(start, end)
        return {"incident_started": self.snapshot.incident["started_at"], "releases": [
            {k: r[k] for k in ("release_id", "service", "time", "kind", "message")}
            for r in self.reading.releases() if low <= epoch(r["time"]) <= high]}

    def _get_release_diff(self, release_id: str) -> dict[str, Any]:
        for release in self.reading.releases():
            if release["release_id"] == release_id:
                return {k: release[k] for k in ("release_id", "service", "time", "message")} | {
                    "diff": release["diff"] or "(first release, no change to show)"}
        raise ValueError(f"there is no release {release_id!r}")

    def _read_source(self, service: str, file: str | None = None) -> dict[str, Any]:
        if file is None:
            return {"service": service, "files": self.reading.source_files(service)}
        return {"service": service, "file": file, "content": self.reading.source(service, file)}

    def _get_db_activity(self) -> dict[str, Any]:
        return self.reading.database()

    def _get_service_health(self) -> dict[str, Any]:
        return self.reading.health()
