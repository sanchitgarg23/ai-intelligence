"""The five faults of the second app. Only the lab and its scorer may read this file's answers."""
import json
from collections.abc import Callable
from dataclasses import dataclass

from connectors.anonchat import releases
from connectors.anonchat.paths import compose, lab_dir
from connectors.spec import AppSpec


def edit(spec: AppSpec, file: str, old: str, new: str) -> None:
    path = lab_dir(spec) / "app" / file
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise RuntimeError(f"cannot apply a change to {file}: the code is not as expected")
    path.write_text(text.replace(old, new), encoding="utf-8")


def redis(spec: AppSpec, *args: str) -> None:
    compose(spec, "exec", "-T", "redis", "redis-cli", *args)


def harmless_release(spec: AppSpec) -> None:
    edit(spec, "server/index.js", "console.log(`Server running on port ${PORT}`);",
         "console.log(`Chat server listening on port ${PORT}`);")
    releases.commit(spec, "chat-server", "Reword the startup message")


def stricter_interests(spec: AppSpec) -> None:
    edit(spec, "server/index.js", "candidates.push({ u, raw: queueData[i], common });",
         "if (common.length >= 2) candidates.push({ u, raw: queueData[i], common });")
    releases.commit(spec, "chat-server", "Matching: favour partners with shared interests")


def early_return(spec: AppSpec) -> None:
    edit(spec, "server/index.js", "        await matchQueue.add(user);\n        await releaseMatchLock(lockToken);\n",
         "        await matchQueue.add(user);\n")
    releases.commit(spec, "chat-server", "Matchmaking: return sooner when a user has to wait")


def store_stops(spec: AppSpec) -> None:
    compose(spec, "stop", "redis")


def store_memory_limit(spec: AppSpec) -> None:
    redis(spec, "CONFIG", "SET", "maxmemory", "1mb")


def bad_queue_entry(spec: AppSpec) -> None:
    entry = {"id": "imported-1", "nickname": "guest", "bio": "restored from an export", "gender": "U",
             "matchPreference": "Any", "textOnly": True, "interests": "music", "deviceId": "imported",
             "timestamp": 4102444800000}
    redis(spec, "LPUSH", "anonchat:queue", json.dumps(entry))


@dataclass(frozen=True)
class Fault:
    id: str
    start: Callable[[AppSpec], None]
    release: bool                       # caused by a release?
    cause: str
    categories: tuple[str, ...]         # first: the strict answer; all: the second score
    services: tuple[str, ...]           # the same
    fix_action: str
    harmless_release_first: bool = False
    also_right: tuple[str, ...] = ()    # other actions shown to repair it on this copy


FAULTS = {f.id: f for f in (
    Fault("N1", stricter_interests, True, "a release pairs only users who share two or more interests",
          ("code_bug",), ("chat-server",), "rollback_release"),
    Fault("N2", early_return, True, "a release stopped releasing the matching lock when a user has to wait",
          ("resource_leak", "code_bug"), ("chat-server",), "rollback_release"),
    Fault("N3", store_stops, False, "the data store is stopped",
          ("dependency_outage",), ("redis",), "restart_service"),
    Fault("N4", store_memory_limit, False, "the data store has a memory limit too small to accept writes",
          ("configuration_error",), ("redis",), "restart_service", harmless_release_first=True),
    Fault("N5", bad_queue_entry, False, "an invalid entry in the waiting queue makes every match attempt crash",
          ("bad_data",), ("redis", "chat-server"), "none",
          also_right=("restart_service",)),
)}
