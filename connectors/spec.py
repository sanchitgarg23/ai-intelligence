"""What an app calls things: read from apps/<name>/app.yaml, so no code needs to hard-code a name."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

APPS = Path(__file__).resolve().parents[1] / "apps"


@dataclass(frozen=True)
class AppSpec:
    name: str
    title: str                       # for example "the notes app": used in "Search the notes app's logs."
    description: str                 # for example "a small notes app": used in "an incident in a small notes app"
    service_noun: str                # for example "notes service": used in "a source file of a notes service"
    components_text: str             # the paragraph that tells an agent how the app is put together
    components: tuple[str, ...]
    log_services: tuple[str, ...]    # services whose logs can be searched
    source_services: tuple[str, ...]  # services whose code can be read
    answer_services: tuple[str, ...]  # places an answer may name as the fault (code adds "none")
    action_target_help: str
    release_example: str             # an example release id, shown in a tool description
    metrics: dict[str, str]          # metric name -> the query that reads it
    history_seconds: int = 600
    metric_step_seconds: int = 2
    locations: dict[str, str] = field(default_factory=dict)
    health: tuple[dict[str, Any], ...] = ()   # the health numbers, with their recovery and alert limits
    recovery: dict[str, float] = field(default_factory=dict)
    alert: dict[str, float] = field(default_factory=dict)
    hints: dict[str, str] = field(default_factory=dict)  # commands to show a person: "start" and "break"

    @property
    def names(self) -> set[str]:
        """Every name that must never be written into agent code or instruction templates."""
        found = {self.name, *self.components, *self.log_services, *self.source_services, *self.answer_services,
                 *self.metrics}
        found |= {v for k, v in self.locations.items() if not k.endswith(("_variable", "_port"))}
        found.add(self.release_example)
        return {n for n in found if n}


def default_name() -> str:
    return str(yaml.safe_load((APPS / "apps.yaml").read_text(encoding="utf-8"))["default"])


def read_spec(path: Path) -> AppSpec:
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    tuples = ("components", "log_services", "source_services", "answer_services")
    return AppSpec(**{k: (tuple(v) if k in (*tuples, "health") else v) for k, v in raw.items()})


def load_spec(name: str) -> AppSpec:
    path = APPS / Path(name).name / "app.yaml"   # a name cannot point outside apps/
    if not path.exists():
        known = sorted(p.parent.name for p in APPS.glob("*/app.yaml"))
        raise ValueError(f"there is no app {name!r}; known apps: {', '.join(known) or 'none'}")
    return read_spec(path)
