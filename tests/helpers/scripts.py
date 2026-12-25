"""Load a script of the repository that is no part of the installed package."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def load_script(path: str) -> ModuleType:
    """The module of ``path``, relative to the repository."""
    name = path.removesuffix(".py").replace("/", "_").replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks its module up while the class is made.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
