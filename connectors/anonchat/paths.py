"""Where the running copy lives. It is outside this project; .env can point somewhere else."""
import subprocess
from pathlib import Path

from connectors.spec import AppSpec
from tools.project import ROOT, env_value


def lab_dir(spec: AppSpec) -> Path:
    found = Path(env_value(spec.locations["root_variable"], spec.locations["root_default"]))
    return found if found.is_absolute() else (ROOT / found).resolve()


def run(spec: AppSpec, *command: str) -> str:
    done = subprocess.run(command, cwd=lab_dir(spec) / "app", capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise RuntimeError(f"{' '.join(command[:4])} failed: {done.stderr.strip()[-400:]}")
    return done.stdout.strip()


def compose(spec: AppSpec, *args: str) -> str:
    return run(spec, "docker", "compose", "-f", "lab/docker-compose.yml", *args)
