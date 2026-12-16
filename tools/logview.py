"""Shows the JSON log files of all services, merged in time order."""
import json
import time
from pathlib import Path
from typing import Any

Line = dict[str, Any]


def parse(text: str) -> Line | None:
    try:
        line = json.loads(text)
    except ValueError:
        return None
    return line if isinstance(line, dict) and "time" in line else None


def read_lines(folder: Path) -> list[Line]:
    lines: list[Line] = []
    for file in folder.glob("*.jsonl*"):
        with file.open(encoding="utf-8", errors="replace") as handle:
            lines.extend(line for line in map(parse, handle) if line)
    return sorted(lines, key=lambda line: line["time"])


def matching(lines: list[Line], request_id: str | None, service: str | None) -> list[Line]:
    return [line for line in lines
            if (not request_id or line.get("request_id") == request_id)
            and (not service or line.get("service") == service)]


def example_request(lines: list[Line]) -> str | None:
    """A recent confirmed order, so there is something complete to follow."""
    confirmed = [line["request_id"] for line in lines if line.get("message") == "order confirmed"]
    return confirmed[-5] if len(confirmed) >= 5 else (confirmed[0] if confirmed else None)


def show(folder: Path, request_id: str | None, service: str | None, count: int, follow: bool) -> None:
    everything = read_lines(folder)
    found = matching(everything, request_id, service)
    if not found:
        print("No matching log lines.")
    for line in found if request_id else found[-count:]:
        print(json.dumps(line))
    if not request_id and not follow:
        example = example_request(everything)
        if example:
            print(f"\nTo follow one checkout through all services:\n  python run.py logs --request {example}")
    if follow:
        seen = found[-1]["time"] if found else ""
        while True:
            time.sleep(1)
            for line in matching(read_lines(folder), request_id, service):
                if line["time"] > seen:
                    print(json.dumps(line), flush=True)
                    seen = line["time"]
