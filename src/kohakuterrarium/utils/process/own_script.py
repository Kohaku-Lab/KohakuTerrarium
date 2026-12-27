"""Scripts of KT that are started by their path."""

import hashlib
import importlib.util
import os
from pathlib import Path

from kohakuterrarium.utils.file.temp import user_temp_folder


def script_of(module: str) -> Path:
    """The file of ``module``, for a program that is given its path (blocking).

    Where KT's modules came over a line and have no files, one is made.
    """
    spec = importlib.util.find_spec(module)
    if spec.origin and os.path.isfile(spec.origin):
        return Path(spec.origin)
    text = spec.loader.get_source(module).encode("utf-8")
    folder = user_temp_folder("scripts")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"{hashlib.sha256(text).hexdigest()[:16]}.py"
    if not path.is_file():
        part = path.with_suffix(f".{os.getpid()}")
        part.write_bytes(text)
        part.replace(path)
    return path


__all__ = ["script_of"]
