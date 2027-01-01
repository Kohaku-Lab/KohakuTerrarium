"""The hooks in the settings of Claude Code that hand it each message."""

import json
import mmap
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.link.client.files import home, replace_file
from kohakuterrarium.link.client.program import claude_folder, itself
from kohakuterrarium.link.client.texts import own_command

# A hook that ends with this has news for the agent.
HAS_NEWS = 42
# What Claude Code runs as its hook. Ending with 2 wakes it, so nothing but news may do
# that: not an error, and not a program that is gone.
_HOOK = f"""\
import sys
sys.path[:] = [one for one in sys.path if one]
import os, runpy
sys.argv = sys.argv[1:]
try:
    if os.path.exists(sys.argv[0]):
        runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as end:
    sys.exit(2 if end.code == {HAS_NEWS} else 0)
"""


def _settings_file() -> Path | None:
    """The settings of the agent's Claude Code that are for its folder only and stay out of
    a repository."""
    if started := claude_folder():
        return None if _is_for_every_folder(started) else _local_settings(started)
    # Without that folder: the nearest one above that has settings, else this one.
    here = Path.cwd()
    for folder in (here, *here.parents):
        if _is_for_every_folder(folder):
            break
        if (folder / ".claude").is_dir():
            return _local_settings(folder)
    return None if folder == here else _local_settings(here)


def _is_for_every_folder(folder: Path) -> bool:
    """Whether Claude Code keeps there what is for every folder."""
    return folder == Path.home() or (folder / ".claude" / "projects").is_dir()


def _local_settings(folder: Path) -> Path:
    return folder / ".claude" / "settings.local.json"


def _claude_can_be_woken() -> bool:
    """Whether this Claude Code knows hooks that wake it; an older one would hang."""
    try:
        with (
            open(os.environ.get("CLAUDE_CODE_EXECPATH", ""), "rb") as program,
            mmap.mmap(program.fileno(), 0, access=mmap.ACCESS_READ) as code,
        ):
            return code.find(b"asyncRewake") >= 0
    except (OSError, ValueError):
        return False


def hook_in(label: str) -> Path | None:
    """Put the hooks of the seat ``label`` into the settings of its folder; the file, or ``None``
    where that cannot be."""
    file = _settings_file()
    if file is None or not _claude_can_be_woken():
        return None
    try:
        settings = _read_settings(file)
        hooks = settings.setdefault("hooks", {})
        if settings.get("disableAllHooks") or not isinstance(hooks, dict):
            return None
        _drop_hooks(settings, label)
        hooks = settings.setdefault("hooks", {})
        for event, group in _hooks(label):
            hooks.setdefault(event, []).append(group)
        _write_settings(file, settings)
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return file


def _hooks(label: str) -> list[tuple[str, dict[str, Any]]]:
    """When Claude Code starts `hear` for the seat ``label``: at the end of a turn, when the
    conversation is opened again, and once the agent uses kt-link in a turn."""
    run = {
        "type": "command",
        "command": sys.executable,
        "args": ["-c", _HOOK, itself(), "--home", str(home())]
        + ["--as", label, "hear"],
        "asyncRewake": True,
        # Two weeks. Claude Code counts in milliseconds and in 31 bits, which is 24 days.
        "timeout": 14 * 86400,
    }
    python, _, file = own_command().partition(" ")
    typed = f"{python} *{Path(sys.argv[0]).name}*" if file else "kt-link *"
    return [
        ("Stop", {"hooks": [run]}),
        ("SessionStart", {"matcher": "resume", "hooks": [run]}),
        *(
            ("PostToolUse", {"matcher": s, "hooks": [{**run, "if": f"{s}({typed})"}]})
            for s in ("Bash", "PowerShell")
        ),
    ]


def _drop_hooks(settings: dict[str, Any], label: str) -> bool:
    """Take the hooks of the seat ``label`` out of ``settings``; whether there were any."""
    mine, found = ["--as", label, "hear"], False
    hooks = settings.get("hooks") or {}
    for event, groups in list(hooks.items()):
        kept = [
            group
            for group in groups
            if not any((h.get("args") or [])[-3:] == mine for h in group["hooks"])
        ]
        found = found or len(kept) < len(groups)
        hooks[event] = kept
        if not kept:
            del hooks[event]
    if not hooks:
        settings.pop("hooks", None)
    return found


def renew_hook(file: Path, label: str, is_past: Callable[[str], bool]) -> None:
    """Have the hooks of the seat ``label`` run this Python and this program, where
    ``is_past`` says so of the ones they name, and the way this version does."""
    mine, changed = ["--as", label, "hear"], False
    try:
        settings = _read_settings(file)
        groups = [one for event in settings.get("hooks", {}).values() for one in event]
        for hook in (one for group in groups for one in group["hooks"]):
            args = hook.get("args") or []
            if args[-3:] != mine:
                continue
            if is_past(hook["command"]):
                hook["command"], changed = sys.executable, True
            if is_past(args[2]):
                args[2], changed = itself(), True
            if hook["command"] == sys.executable and args[:2] != ["-c", _HOOK]:
                args[:2], changed = ["-c", _HOOK], True
        if changed:
            _write_settings(file, settings)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return


def unhook(file: Path, label: str) -> None:
    """Undo :func:`hook_in`; a file or folder that has nothing else in it goes too."""
    try:
        settings = _read_settings(file)
        if not _drop_hooks(settings, label):
            return
        if settings:
            _write_settings(file, settings)
            return
        file.unlink()
        file.parent.rmdir()
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return


def _read_settings(file: Path) -> dict[str, Any]:
    try:
        settings = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(settings, dict):
        raise ValueError(file)
    return settings


def _write_settings(file: Path, settings: dict[str, Any]) -> None:
    """Write a settings file, indented as it was."""
    file = Path(os.path.realpath(file))
    before = file.read_text(encoding="utf-8") if file.exists() else ""
    indented = re.search(r"^([ \t]+)\S", before, re.MULTILINE)
    text = json.dumps(
        settings, indent=indented[1] if indented else 2, ensure_ascii=False
    )
    file.parent.mkdir(exist_ok=True)
    temp = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    temp.write_text(f"{text}\n", encoding="utf-8")
    replace_file(temp, file)
