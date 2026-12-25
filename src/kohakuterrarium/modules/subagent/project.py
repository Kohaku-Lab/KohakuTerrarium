"""Sub-agents that a project keeps in its folder, each in ``.kt/subagents/NAME.md``."""

import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.profiles.resolve import get_profile
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.skill_docs import parse_frontmatter, read_skill_text
from kohakuterrarium.utils.limits import is_open

SUBAGENT_FOLDER = Path(".kt", "subagents")
# What one has that names no tools, and which tools make it one that changes things.
_READING = ("read", "glob", "grep", "tree")
_CHANGING = frozenset(
    {"write", "edit", "multi_edit", "notebook_edit", "bash", "python"}
)
_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
_KEYS = frozenset(
    {"name", "description", "tools", "model", "can_modify", "max_turns", "timeout"}
)
_OWN_MODEL = frozenset({"inherit", "parent", "default", "subagent-default"})


@dataclass(frozen=True)
class FoundSubAgent:
    """One sub-agent of a project and the file that says so."""

    config: SubAgentConfig
    file: str


def read_project_subagents(
    folders: list[Path],
) -> tuple[dict[str, FoundSubAgent], list[str]]:
    """The sub-agents of ``folders`` by name, and what their user should know.

    Of two with one name that of the later folder counts. Requires blocking.
    """
    found: dict[str, FoundSubAgent] = {}
    notes: list[str] = []
    for file in _files(folders):
        try:
            state = file.stat()
            config, told = _read(file, state.st_mtime_ns, state.st_size)
        except OSError:
            continue
        shown = (SUBAGENT_FOLDER / file.name).as_posix()
        notes += [f"{shown}: {note}" for note in told]
        if config is None:
            continue
        if config.model and not _is_known(config.model):
            notes.append(
                f"{shown}: the model {config.model!r} is not known here, so this "
                "sub-agent uses that of its creature"
            )
            config = replace(config, model=None)
        found[config.name] = FoundSubAgent(config, shown)
    return found, notes


def _files(folders: list[Path]) -> list[Path]:
    found: list[Path] = []
    for folder in folders:
        try:
            here = sorted((folder / SUBAGENT_FOLDER).glob("*.md"))
            found += [
                one
                for one in here
                if one.name.lower() != "readme.md" and one.is_file() and is_open(one)
            ]
        except OSError:
            continue
    return found


def _is_known(model: str) -> bool:
    return model.lower() in _OWN_MODEL or get_profile(model) is not None


@lru_cache(maxsize=256)
def _read(
    file: Path, _changed: int, _size: int
) -> tuple[SubAgentConfig | None, tuple[str, ...]]:
    """The sub-agent of one file, None without a usable one, and notes on it."""
    given, body = parse_frontmatter(read_skill_text(file) or "")
    given = given if isinstance(given, dict) else {}
    name = str(given.get("name") or file.stem).strip()
    if not _NAME.fullmatch(name):
        return None, (
            f"left out, since the name {name!r} has other characters than letters, "
            "digits, _ and -",
        )
    description = " ".join(str(given.get("description") or "").split())
    if not description or not body:
        missing = "instructions below the ---" if description else "`description`"
        return None, (f"left out, since it has no {missing}",)
    notes = [
        f"`{key}` is not a setting of such a file and does nothing"
        for key in given
        if key not in _KEYS
    ]
    tools = _tool_names(given.get("tools"))
    if tools is None:
        notes.append("`tools` is no list of names, so it has read, glob, grep and tree")
        tools = list(_READING)
    changes = given.get("can_modify")
    config = SubAgentConfig(
        name=name,
        description=description,
        tools=tools,
        system_prompt=body,
        can_modify=(
            changes if isinstance(changes, bool) else not _CHANGING.isdisjoint(tools)
        ),
        model=str(given.get("model") or "").strip() or None,
        max_turns=int(_number(given, "max_turns", notes)),
        timeout=_number(given, "timeout", notes),
    )
    return config, tuple(notes)


def _tool_names(given: Any) -> list[str] | None:
    """The names of a list, or of one line with commas; None when it is neither."""
    if given is None:
        return list(_READING)
    if isinstance(given, str):
        given = given.split(",")
    if not isinstance(given, list) or not all(isinstance(one, str) for one in given):
        return None
    return list(dict.fromkeys(name for one in given if (name := one.strip())))


def _number(given: dict[str, Any], key: str, notes: list[str]) -> float:
    value = given.get(key)
    if value is None:
        return 0
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return value
    notes.append(f"`{key}` is no number, so there is no such limit")
    return 0


__all__ = ["SUBAGENT_FOLDER", "FoundSubAgent", "read_project_subagents"]
