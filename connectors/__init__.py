"""Finds an app by name: its apps/<name>/app.yaml and its connector in connectors/<name>/."""
import importlib
from dataclasses import dataclass

from connectors.base import PARTS, TOOL_PART, ActionSpec, Connector, NotAvailable, Reading
from connectors.spec import AppSpec, default_name, load_spec

__all__ = ["PARTS", "TOOL_PART", "ActionSpec", "App", "AppSpec", "Connector", "NotAvailable", "Reading",
           "active", "load", "register", "use"]


@dataclass(frozen=True)
class App:
    spec: AppSpec
    connector: Connector

    @property
    def name(self) -> str:
        return self.spec.name


_loaded: dict[str, App] = {}
_active: list[str] = []


def load(name: str | None = None) -> App:
    name = name or default_name()
    if name not in _loaded:
        spec = load_spec(name)
        module = importlib.import_module(f"connectors.{spec.name}")
        _loaded[name] = App(spec, module.Connector(spec))
    return _loaded[name]


def register(app: App) -> None:
    """Add an app that is not in apps/ (used by tests for a tiny pretend app)."""
    _loaded[app.name] = app


def use(name: str | None) -> App:
    """Choose the app for this run (the --app option)."""
    app = load(name)
    _active[:] = [app.name]
    return app


def active() -> App:
    return load(_active[0] if _active else None)
