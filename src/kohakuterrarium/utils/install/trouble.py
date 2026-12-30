"""What a command says when it cannot run because its install is not whole."""

import traceback
from collections.abc import Iterator, Sequence

from kohakuterrarium.launcher.package_install import SITE, package_install
from kohakuterrarium.launcher.trouble.managed import repair_there
from kohakuterrarium.utils.install.health import (
    DAMAGED,
    MISSING,
    MOVED,
    NEWER,
    UNFIT,
    Fault,
    faults,
    outdated,
)
from kohakuterrarium.utils.install.kind import repair_command
from kohakuterrarium.utils.install.words import INSTALL_AGAIN, NOT_WHOLE, OUTDATED, say
from kohakuterrarium.utils.platform.cpp_runtime import missing_cpp_runtime

# More of them say no more than that everything is to be installed again.
_NAMED = 6

_SAID = {
    MISSING: "{package} is missing",
    UNFIT: "{package} {version} does not fit, {needs} is needed",
    # Told as a fault only where something failed.
    NEWER: "{package} {version} does not fit, {needs} is needed",
    MOVED: "the kt command was made for {needs}, which is gone",
    DAMAGED: "files of {package} are missing or not its own",
}


def fault_lines(found: Sequence[Fault]) -> list[str]:
    """What is wrong, one line for each package."""
    lines = []
    for fault in found[:_NAMED]:
        values = {"package": fault.package, "version": fault.version}
        lines.append(say(_SAID[fault.kind], **values, needs=fault.needs))
    if len(found) > _NAMED:
        lines.append(say("and {number} more", number=len(found) - _NAMED))
    return lines


def newer_lines(found: Sequence[Fault]) -> list[str]:
    """What is above the versions KT is tested with and works, one line for each."""
    said = (
        "{package} {version} is newer than the one KT is tested with; nothing needs to "
        "be done"
    )
    return [say(said, package=f.package, version=f.version) for f in found]


def repair_lines(found: Sequence[Fault]) -> list[str]:
    """The one command that repairs all of ``found``, or who does it."""
    damaged = [
        f"{fault.package}=={fault.version}"
        for fault in found
        if fault.kind in (DAMAGED, MOVED) and fault.version
    ]
    only_files = len(damaged) == len(found) <= _NAMED
    if command := repair_command(damaged, only_files):
        return [say("Repair it with:"), f"  {command}"]
    if package := package_install():
        return [repair_there(package)]
    return [say(INSTALL_AGAIN, site=SITE)]


def misfit(package: str) -> str:
    """That the library ``package`` is not one KT can use, and the command that repairs
    it, in one line; empty when it fits. Reads the file lists of every library."""
    found = [
        fault
        for fault in faults()
        if fault.package.lower() == package and fault.kind != NEWER
    ]
    lines = (*fault_lines(found), " ".join(repair_lines(found))) if found else ()
    return "; ".join(" ".join(line.split()) for line in lines)


def _causes(error: BaseException | None) -> Iterator[BaseException]:
    while error is not None:
        yield error
        error = error.__cause__ or error.__context__


def _while_importing(error: BaseException) -> bool:
    """Whether ``error`` came up while a module was loaded, not while it did its work."""
    frames = traceback.walk_tb(error.__traceback__)
    return isinstance(error, ImportError) or any(
        frame.f_code.co_filename.startswith("<frozen importlib") for frame, _ in frames
    )


def install_lines(reason: str = "") -> list[str]:
    """What is wrong with this install and the command that repairs it; empty when whole."""
    if not (found := faults()):
        return []
    wrong = [f"  {line}" for line in (*fault_lines(found), reason) if line]
    return [say(NOT_WHOLE), *wrong, *repair_lines(found)]


def outdated_lines() -> list[str]:
    """What to tell the user of a checkout whose libraries are too old for its code."""
    if not (found := outdated()):
        return []
    wrong = [f"  {line}" for line in fault_lines(found)]
    return [say(OUTDATED), *wrong, *repair_lines(found)]


def explained(error: BaseException) -> list[str]:
    """What to tell the user when ``error`` comes from an install that is not whole.

    Empty when the install has no part in it: then it is a fault in the code.
    """
    if not any(_while_importing(one) for one in _causes(error)):
        return []
    reason = f"{type(error).__name__}: {error}"
    if lines := install_lines(reason):
        return lines
    if isinstance(error, ImportError) and (missing := missing_cpp_runtime(say)):
        return [say(NOT_WHOLE), f"  {reason}", missing]
    return []


def explained_text(error: BaseException) -> str:
    """:func:`explained` as one text."""
    return "\n".join(explained(error))


__all__ = [
    "explained",
    "explained_text",
    "fault_lines",
    "install_lines",
    "misfit",
    "newer_lines",
    "outdated_lines",
    "repair_lines",
]
