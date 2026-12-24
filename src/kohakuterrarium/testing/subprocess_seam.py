"""The scripted model of a whole process, chosen by ``KT_TEST_LLM_SCRIPT``.

The variable names a ``{"script": [...]}`` file, read again whenever a provider
is created, so a test can change the replies of a running process. An entry is
a reply string or a :class:`ScriptEntry` field mapping (``response``,
``calls``, ``match``, ``find``, ``delay_per_chunk``, ``chunk_size``, ``breaks``).
``llm.scripted_model`` puts the factory in place.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


def _read_script(path: Path) -> list[Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    script = data.get("script") if isinstance(data, dict) else None
    if not isinstance(script, list):
        raise ValueError(f'{path} has no "script" list')
    return [
        ScriptEntry(**entry) if isinstance(entry, dict) else entry for entry in script
    ]


def _load_script(path: Path) -> list[Any]:
    """The script now, or one ``"OK"`` while the file cannot be read."""
    try:
        return _read_script(path)
    except (OSError, TypeError, ValueError):
        return ["OK"]


def scripted_factory(path: str) -> Callable[..., ScriptedLLM]:
    """A stand-in for any provider factory that answers from the script at ``path``.

    Raises:
        OSError, TypeError or ValueError: ``path`` is not a readable script now.
    """
    script_path = Path(path).resolve()
    _read_script(script_path)

    def build(*args: Any, **kwargs: Any) -> ScriptedLLM:
        return ScriptedLLM(_load_script(script_path))

    return build


__all__ = ["scripted_factory"]
