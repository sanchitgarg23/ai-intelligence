"""`python run.py connect <app.yaml>`: checks that an app is described well enough to be investigated.

It reads and reports. It runs no action and changes nothing in the app."""
from pathlib import Path

import connectors
from connectors.spec import APPS, AppSpec, read_spec


def problems(spec: AppSpec) -> list[str]:
    found = []
    if not spec.health or not any(n.get("recovered") for n in spec.health):
        found.append("health: give at least one number with a 'recovered' limit")
    for number in spec.health:
        missing = [k for k in ("key", "label", "format", "query") if k not in number]
        if number.get("alert") and "symptom" not in number:
            missing.append("symptom")
        if missing:
            found.append(f"health {number.get('key', '?')}: missing {', '.join(missing)}")
    if spec.health and not {"hold_seconds", "timeout_seconds"} <= set(spec.recovery):
        found.append("recovery: give hold_seconds and timeout_seconds")
    if spec.health and not {"hold_seconds", "clear_seconds"} <= set(spec.alert):
        found.append("alert: give hold_seconds and clear_seconds")
    if not spec.answer_services:
        found.append("answer_services: name the places a fault can be")
    return found


def connect(yaml_path: str) -> str:
    path = Path(yaml_path).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"no such file: {yaml_path}")
    spec = read_spec(path)
    if found := problems(spec):
        raise ValueError("the app is not ready:\n  " + "\n  ".join(found))
    expected = APPS / spec.name / "app.yaml"
    if path != expected:
        raise ValueError(f"save this file as apps/{spec.name}/app.yaml, then run connect on it there")
    try:
        app = connectors.load(spec.name)
    except ModuleNotFoundError as error:
        raise ValueError(f"write the connector in connectors/{spec.name}/ first ({error})") from None
    numbers = {}
    try:
        numbers = app.connector.world().numbers()
    except (RuntimeError, OSError):
        pass
    lines = [f"Connected: {spec.name} ({spec.description})",
             f"Can check:     {', '.join(sorted(app.connector.parts))}",
             f"Cannot check:  {', '.join(app.connector.unavailable()) or 'nothing'}",
             "Actions:       " + (", ".join(a.name for a in app.connector.actions) or "none (investigate only)"),
             "Health now:    " + (", ".join(f"{n['label']} = {numbers.get(n['key'])}" for n in spec.health)
                                  if numbers else "not readable (is the app running?)"),
             f"Next:          python run.py investigate <incident id> --app {spec.name}"]
    return "\n".join(lines)
