"""Reads back a recorded incident of this app: the files that capture.py wrote. It has no database part."""
import json
from pathlib import Path
from typing import Any

from connectors.base import Reading, SourceFolder
from connectors.spec import AppSpec


class AnonchatReading(Reading):
    def __init__(self, folder: Path, spec: AppSpec) -> None:
        self.folder = folder
        self._metrics = self._load("metrics.json")
        self._releases = self._load("releases.json")
        self._health = self._load("health.json")
        with (folder / "logs.jsonl").open(encoding="utf-8") as handle:
            self._logs = [json.loads(line) for line in handle]
        self._source = SourceFolder(folder / "source", spec.source_services, spec.service_noun)

    def _load(self, name: str) -> Any:
        return json.loads((self.folder / name).read_text(encoding="utf-8"))

    def logs(self) -> list[dict[str, Any]]:
        return self._logs

    def metrics(self, name: str) -> dict[str, list[list[float]]]:
        return self._metrics.get(name, {})

    def releases(self) -> list[dict[str, Any]]:
        return self._releases

    def source_files(self, service: str) -> list[str]:
        return self._source.files(service)

    def source(self, service: str, file: str) -> str:
        return self._source.read(service, file)

    def health(self) -> dict[str, Any]:
        return self._health
