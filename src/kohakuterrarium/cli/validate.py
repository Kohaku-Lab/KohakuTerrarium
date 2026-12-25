"""``kt validate [PATH]``: the check of a package for its author, and for a CI."""

import sys
from pathlib import Path

from kohakuterrarium.builtins.command_words.turn_error import said_reason
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.errors import KTError
from kohakuterrarium.package_check import Checked, Fault, check


def _shown(file: Path) -> str:
    """``file`` as seen from the folder one is in, whole when it is elsewhere."""
    try:
        return str(file.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(file)


def fault_line(fault: Fault) -> str:
    """One fault as ``file:line: what is wrong``, as compilers say it."""
    said = " ".join(said_reason(fault.text).split())
    if fault.minor:
        said = say("note: {said}", said=said)
    return f"{_shown(fault.file)}:{fault.line}: {said}"


def summary(checked: Checked) -> str:
    """What was looked at, and how many faults there are."""
    if count := len(checked.faults):
        return say("{name}: faults: {count}", name=checked.name, count=count)
    held = ", ".join(f"{say(kind)}: {count}" for kind, count in checked.parts.items())
    name = f"{checked.name} [{held}]" if held else checked.name
    return say("{name}: no faults", name=name)


def validate_cli(target: str = ".") -> int:
    """Print each fault of ``target``; 0 when nothing keeps it from working."""
    try:
        checked = check(target)
    except (KTError, ValueError, OSError) as error:
        print(say("Error: {error}", error=reason(error)), file=sys.stderr)
        return 1
    for fault in checked.found:
        print(fault_line(fault))
    print(summary(checked))
    return 1 if checked.faults else 0
