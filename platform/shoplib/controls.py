"""Small JSON files that change how a running component behaves, without a restart."""
import json
import logging
import os
import random
import threading
import time
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def operator_settings() -> dict[str, Any]:
    """Settings an operator may change while the shop runs (rate limit, payment provider)."""
    return read_json(Path(os.environ.get("STATE_DIR", "/state")) / "controls.json")


def environment_settings(component: str) -> dict[str, Any]:
    """Conditions around a component, set from outside the shop."""
    return read_json(Path(os.environ.get("CONTROL_DIR", "/control")) / f"{component}.json")


def start_background_warnings(component: str, logger: logging.Logger) -> None:
    """Some components print routine warnings from time to time, as real software does."""
    def run() -> None:
        while True:
            messages = environment_settings(component).get("warnings")
            if messages:
                logger.warning(random.choice(messages))
                time.sleep(random.uniform(2, 6))
            else:
                time.sleep(2)

    threading.Thread(target=run, daemon=True).start()
