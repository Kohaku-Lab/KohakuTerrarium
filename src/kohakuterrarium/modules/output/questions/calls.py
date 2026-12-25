"""The calls listed with a question, compared exactly with those that are made."""

import json
import ntpath
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

MAX_CALLS = 10
SHELL = "bash"
_TOOL_CALL = re.compile(r"([A-Za-z_]\w*)\s+(\{.*\})", re.DOTALL)
# "bash cp a b": the tool named before its command, which bash takes for a script.
_NAMED_SHELL = re.compile(rf"{SHELL}\s+(?=([\w-]*\w)(?:\s|$))(?!-)")
# `cd FOLDER && ` before a command; a name the shell would change is not read.
_INTO_FOLDER = re.compile(
    r"""cd\s+(?:"([^"$`\n]+)"|'([^'\n]+)'|([^\s"'$`;&|()<>*?~]+))\s*&&\s*(?=\S)"""
)
# What a call may carry without doing anything else.
_NOT_COMPARED = frozenset({"_tool_call_id", "run_in_background"})
_NOT_COMPARED_IN_SHELL = frozenset({"timeout", "allow_concurrent"})


def call_key(tool: str, args: dict[str, Any], cwd: str = "") -> str:
    """One text for all calls that do the same, those from ``cwd`` if it is given."""
    kept = _compared(tool, args)
    if tool == SHELL and cwd and isinstance(kept.get("command"), str):
        kept["command"] = _in_folder(kept["command"], cwd)
    return json.dumps(kept, sort_keys=True, ensure_ascii=False, default=str)


def _in_folder(command: str, cwd: str) -> str:
    """``command`` without the step into the folder it runs in anyway."""
    if (found := _INTO_FOLDER.match(command)) is None:
        return command
    into = _folder(found[1] or found[2] or found[3])
    return command[found.end() :] if into == _folder(cwd) else command


def _folder(path: str) -> str:
    if os.name != "nt":
        return os.path.normpath(path)
    # Git Bash writes J:\work as /j/work.
    path = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", path)
    return ntpath.normcase(ntpath.normpath(path))


def _compared(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    left_out = _NOT_COMPARED | (_NOT_COMPARED_IN_SHELL if tool == SHELL else set())
    kept = {key: value for key, value in args.items() if key not in left_out}
    if tool == SHELL and kept.get("type") == SHELL:
        del kept["type"]
    return kept


def read_call(
    text: str,
    cwd: str,
    current_call: Callable[[str, dict[str, Any]], tuple[str, dict[str, Any]] | None],
    describe: Callable[[dict[str, Any]], str],
) -> dict[str, str]:
    """One entry of ``then``: a command, or the name of a tool and its arguments.

    ``current_call`` gives the call of a tool the creature has, else None, and
    ``describe`` the arguments as a person reads them. Raises ``ValueError`` when a
    display would hide a part of the entry.
    """
    text = text.strip()
    if not text:
        raise ValueError("an entry of `then` is empty")
    if found := _TOOL_CALL.fullmatch(text):
        try:
            args = json.loads(found[2])
        except ValueError:
            args = None
        call = current_call(found[1], args) if isinstance(args, dict) else None
        if call and (plain := _plain_command(*call)):
            text = plain
        elif call:
            shown = f"{call[0]}\n{describe(call[1])}"
            return {"tool": call[0], "call": call_key(*call), "shown": shown}
    elif (named := _NAMED_SHELL.match(text)) and not Path(cwd, named[1]).exists():
        text = text[named.end() :]
    shown = describe({"command": text}).removeprefix("command: ")
    if "\n" not in text and shown != text:
        raise ValueError("an entry of `then` has characters that nobody can see")
    return {
        "tool": SHELL,
        "call": call_key(SHELL, {"command": text}, cwd),
        "shown": text,
        "cwd": cwd,
    }


def _plain_command(tool: str, args: dict[str, Any]) -> str:
    """The command of a shell call that says nothing else, else ""."""
    kept = _compared(tool, args)
    command = kept.get("command")
    alone = tool == SHELL and len(kept) == 1 and isinstance(command, str)
    return command.strip() if alone else ""


__all__ = ["MAX_CALLS", "SHELL", "call_key", "read_call"]
