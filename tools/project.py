"""Paths and settings every part of the project shares (not tied to any app)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def env_value(name: str, default: str) -> str:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name:
                return value.strip() or default
    return default
