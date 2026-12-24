"""Files with the whole output of calls whose answer shows only a part of it."""

import os
import tempfile
from typing import Any

from kohakuterrarium.utils.file.temp import user_temp_folder
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def new_output_file(name: str) -> Any:
    """A new file for the output of the tool ``name``, open for bytes; it stays."""
    folder = user_temp_folder("output")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = "".join(c if c.isalnum() else "_" for c in name)[:40]
    return tempfile.NamedTemporaryFile(
        prefix=f"{name or 'output'}_", suffix=".log", dir=folder, delete=False
    )


def keep_whole(text: str, name: str) -> str:
    """Write ``text`` to a file and return its path, empty when that fails (blocking)."""
    try:
        with new_output_file(name) as file:
            file.write(text.encode("utf-8", "replace"))
    except OSError as e:
        logger.warning("Could not keep the whole output", tool_name=name, error=str(e))
        return ""
    return file.name


def shown_file(path: str) -> str:
    """``path`` as every tool and shell takes it."""
    return path.replace("\\", "/") if os.name == "nt" else path


__all__ = ["keep_whole", "new_output_file", "shown_file"]
