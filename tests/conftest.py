import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "platform")]


def load_service_module(service: str, name: str) -> ModuleType:
    """Load one file of a service; services have files with the same names (main.py, settings.py)."""
    full_name = f"{service}_{name}"
    spec = importlib.util.spec_from_file_location(full_name, ROOT / "shop-template" / service / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = module
    spec.loader.exec_module(module)
    return module
