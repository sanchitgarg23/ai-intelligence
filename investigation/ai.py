"""A small client for any OpenAI-compatible endpoint: limits, retries, a cache and cost counting.

The cache makes a stopped run resumable: asking the same question in the same run again reads
the saved answer instead of calling the model.
"""
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools import stack

RETRY_STATUS = {408, 429, 500, 502, 503, 529}
MAX_ATTEMPTS = 6
LONGEST_WAIT_SECONDS = 300


class AIError(RuntimeError):
    pass


class StopRun(AIError):
    """Stops the whole investigation (a limit or a safety check), not just one agent."""


def setting(name: str, default: str = "") -> str:
    return os.environ.get(name) or stack.env_value(name, default)


@dataclass
class Config:
    base_url: str
    model: str
    api_key: str = ""
    per_minute: int = 20
    per_day: int = 1000
    price_in: float = 0.0   # per million tokens
    price_out: float = 0.0
    provider: str = "openai"  # or "claude_code": the Claude Code login, through `claude -p`

    @classmethod
    def from_env(cls) -> "Config":
        provider = setting("AI_PROVIDER", "openai")
        base_url, model, key = setting("AI_BASE_URL"), setting("AI_MODEL"), setting("AI_API_KEY")
        if provider == "claude_code":
            if not model:
                raise AIError("Set AI_MODEL in .env (see .env.example).")
            return cls("claude_code", model, "", int(setting("AI_REQUESTS_PER_MINUTE", "20")),
                       int(setting("AI_REQUESTS_PER_DAY", "1000")), provider=provider)
        if provider != "openai":
            raise AIError(f"unknown AI_PROVIDER {provider!r}")
        if not (base_url and model and key):
            raise AIError("Set AI_BASE_URL, AI_MODEL and AI_API_KEY in .env (see .env.example).")
        return cls(base_url.rstrip("/"), model, key, int(setting("AI_REQUESTS_PER_MINUTE", "20")),
                   int(setting("AI_REQUESTS_PER_DAY", "1000")), float(setting("AI_PRICE_INPUT_PER_MTOK", "0")),
                   float(setting("AI_PRICE_OUTPUT_PER_MTOK", "0")))

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.price_in + completion_tokens * self.price_out) / 1_000_000


def write_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    temporary.replace(path)


class RequestLimit:
    """Remembers when requests were sent, across restarts, to stay within the provider's limits."""

    def __init__(self, path: Path, per_minute: int, per_day: int, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.path, self.per_minute, self.per_day = path, per_minute, per_day
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()  # several agents may ask at the same time

    def wait_for_slot(self) -> None:
        with self.lock:
            self._wait()

    def _wait(self) -> None:
        while True:
            now = self.clock()
            sent = json.loads(self.path.read_text()) if self.path.exists() else []
            sent = [t for t in sent if now - t < 86400]
            if len(sent) >= self.per_day:
                raise StopRun(f"Daily limit of {self.per_day} requests reached. Run the same command later; "
                              "finished calls are saved and will not be repeated.")
            recent = [t for t in sent if now - t < 60]
            if len(recent) < self.per_minute:
                write_atomic(self.path, sent + [now])
                return
            self.sleep(max(0.5, 60 - (now - recent[-self.per_minute])))


class AIClient:
    def __init__(self, config: Config, folder: Path, sleep: Callable[[float], None] = time.sleep) -> None:
        self.config, self.sleep = config, sleep
        self.cache = folder / "cache"
        self.limit = RequestLimit(folder / "requests.json", config.per_minute, config.per_day, sleep=sleep)

    def key(self, payload: dict[str, Any], run_number: int) -> str:
        identity = {"url": self.config.base_url, "run": run_number, "payload": payload}
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], run_number: int,
             tool_choice: Any = "auto", max_tokens: int = 1500) -> dict[str, Any]:
        """Returns {message, usage, seconds, cached, at}."""
        payload = {"model": self.config.model, "messages": messages, "tools": tools, "tool_choice": tool_choice,
                   "temperature": 0.2, "max_tokens": max_tokens}
        saved = self.cache / f"{self.key(payload, run_number)}.json"
        if saved.exists():
            return json.loads(saved.read_text(encoding="utf-8")) | {"cached": True}
        started = time.time()
        message, usage, extra = self._request(payload)
        answer = {"message": message, "seconds": round(time.time() - started, 2),
                  "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "usage": usage} | extra
        write_atomic(saved, answer)
        return answer | {"cached": False}

    def _request(self, payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, int], dict[str, Any]]:
        """Ask the model once. Returns (message, token usage, extra facts to keep)."""
        body = self._send(payload)
        try:
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as error:
            raise AIError(f"unexpected answer from the AI service: {str(body)[:300]}") from error
        usage = body.get("usage") or {}
        return message, {"prompt_tokens": usage.get("prompt_tokens", 0),
                         "completion_tokens": usage.get("completion_tokens", 0)}, {}

    def _send(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{self.config.base_url}/chat/completions", data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.config.api_key}", "Content-Type": "application/json",
                     "User-Agent": "incident-team/1.0"})
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self.limit.wait_for_slot()
            wait = min(2 ** attempt, 60)
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors="replace")[:400]
                # Some services reject a badly formed tool call with status 400; asking again usually works.
                if error.code not in RETRY_STATUS and "tool_use_failed" not in detail:
                    raise AIError(f"the AI service refused the request ({error.code}): {detail}") from None
                wait = float(error.headers.get("Retry-After") or wait)
                problem = f"status {error.code}: {detail}"
            except (urllib.error.URLError, TimeoutError, ValueError) as error:
                problem = str(error)
            if wait > LONGEST_WAIT_SECONDS:
                raise AIError(f"the AI service asks to wait {wait:.0f}s. Run the same command later.")
            if attempt < MAX_ATTEMPTS:
                print(f"  AI call failed ({problem[:120]}); retrying in {wait:.0f}s", flush=True)
                self.sleep(wait)
        raise AIError(f"the AI service failed {MAX_ATTEMPTS} times: {problem}")
