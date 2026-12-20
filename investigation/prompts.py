"""Agent instructions are templates (investigation/templates/*.txt) filled in from the app's app.yaml."""
import re
from pathlib import Path

import connectors
from connectors import App
from investigation import answer as answers

TEMPLATES = Path(__file__).resolve().parent / "templates"


def render(template: str, values: dict[str, str]) -> str:
    """Fills {{name}} holes. An unknown or unfilled hole is an error, never silently left in the text."""
    text = (TEMPLATES / f"{template}.txt").read_text(encoding="utf-8")
    holes = set(re.findall(r"\{\{(\w+)\}\}", text))
    if holes != set(values):
        raise ValueError(f"template {template} needs {sorted(holes)}, got {sorted(values)}")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], text)


def _common(app: App) -> dict[str, str]:
    return {"description": app.spec.description, "components": app.spec.components_text,
            "categories": "\n".join(f"- {name}: {text}" for name, text in answers.CATEGORIES.items()),
            "guidance": answers.GUIDANCE}


def _missing(app: App, text: str) -> str:
    parts = answers.unchecked_parts(app)
    if not parts:  # an app with every part gets exactly the text above, nothing added
        return text
    return text + "\n" + render("unavailable", {"parts": ", ".join(parts)})


def single(app: App | None = None) -> str:
    app = app or connectors.active()
    return _missing(app, render("single", _common(app)))


def team(app: App | None = None) -> str:
    app = app or connectors.active()
    return _missing(app, render("team", _common(app)))
