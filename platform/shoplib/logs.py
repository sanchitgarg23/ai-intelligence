"""One JSON line per event: time, service, level, message, request id, release id."""
import json
import logging
import os
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from shoplib.controls import start_background_warnings

# A ContextVar is a variable with a separate value for each request being handled,
# so two checkouts running at the same time never mix up their request ids.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str, release_id: str) -> None:
        super().__init__()
        self.service = service
        self.release_id = release_id

    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "service": self.service,
            "level": record.levelname,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            "release_id": self.release_id,
        }
        line.update(getattr(record, "fields", {}))
        if record.exc_info:
            line["error"] = self.formatException(record.exc_info)[-2000:]
        return json.dumps(line, default=str)


def read_release_id(service: str) -> str:
    """The deploy tool writes the running release id to this file before a restart."""
    path = Path(os.environ.get("STATE_DIR", "/state")) / f"release-{service}"
    try:
        return path.read_text().strip()
    except OSError:
        return "none"  # this component is not released through the deploy tool


def setup_logging(service: str) -> logging.Logger:
    formatter = JsonFormatter(service, read_release_id(service))
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    log_dir = os.environ.get("LOG_DIR")
    if log_dir:
        handlers.append(RotatingFileHandler(Path(log_dir) / f"{service}.jsonl",
                                            maxBytes=20_000_000, backupCount=3))
    root = logging.getLogger()
    root.handlers = []
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
    root.setLevel(logging.INFO)
    # The web server and HTTP client have their own chatty loggers; keep only problems.
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logger = logging.getLogger(service)
    start_background_warnings(service, logger)
    return logger


def event(logger: logging.Logger, level: int, message: str, **fields: Any) -> None:
    logger.log(level, message, extra={"fields": fields})
