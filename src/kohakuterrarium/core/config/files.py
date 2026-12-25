"""The files that an inherited config names."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

CONFIG_NAMES = ("config.yaml", "config.yml", "config.json", "config.toml")
_LISTS = ("tools", "subagents", "triggers", "plugins")
_PROMPT_FILES = ("prompt_file", "extra_prompt_file")


def _changed(entry: Any, keys: Sequence[str], found: Callable[[Any], Any]) -> Any:
    """``entry`` with the files under ``keys`` where they are."""
    if not isinstance(entry, dict):
        return entry
    return {**entry, **{key: found(entry[key]) for key in keys if key in entry}}


def config_folders(module: Path) -> list[Path]:
    """The folder of a config's module, and those above it up to the config's own."""
    folders = list(module.parents)
    for i, folder in enumerate(folders):
        if any((folder / name).is_file() for name in CONFIG_NAMES):
            return folders[: i + 1]
    return folders[:1]


def with_files(data: dict[str, Any], found: Callable[[Any], Any]) -> dict[str, Any]:
    """``data`` with ``found(file)`` for each file that the parts of a config name."""
    result = dict(data)
    for key in _LISTS:
        if isinstance(data.get(key), list):
            result[key] = [_changed(one, ["module"], found) for one in data[key]]
    if isinstance(data.get("subagents"), list):
        result["subagents"] = [
            _changed(
                _changed(one, _PROMPT_FILES, found),
                ["options"],
                lambda options: _changed(options, _PROMPT_FILES, found),
            )
            for one in result["subagents"]
        ]
    for key in ("input", "output"):
        if key in data:
            result[key] = _changed(data[key], ["module"], found)
    if isinstance(data.get("output"), dict):
        result["output"] = _changed(
            result["output"],
            ["named_outputs"],
            lambda named: (
                {name: _changed(one, ["module"], found) for name, one in named.items()}
                if isinstance(named, dict)
                else named
            ),
        )
    context = data.get("prompt_context_files")
    if isinstance(context, dict):
        result["prompt_context_files"] = _changed(context, list(context), found)
    return result


def with_found_files(
    data: dict[str, Any], folders: Sequence[Path], *, keep_own: bool = True
) -> dict[str, Any]:
    """``data`` with the full path of each file that only an inherited folder has.

    ``folders`` go from the creature's own to the one ``data`` was read from; the
    first that has a file counts. What the creature's own folder has, or none of
    them, stays as it is written; without ``keep_own`` only the latter does.
    """

    def found(value: Any) -> Any:
        if not isinstance(value, str) or not value or value.startswith("@"):
            return value
        for folder in folders:
            path = folder / Path(value).expanduser()
            if path.is_file():
                own = keep_own and folder == folders[0]
                return value if own else str(path.resolve())
        return value

    return with_files(data, found)
