"""The programs that run: where they lie, who started them, and how to ask one to quit."""

import ctypes
import os
import signal
from ctypes import c_bool, c_char, c_int, c_int32, c_uint32, c_uint64, c_void_p
from pathlib import Path

from kohakuterrarium.computer.macos.hand.system import core

_ABOUT, _WORK = 3, 4
_LONGEST_PATH = 4096
_ANY_ROLE = 0xFFFFFFFF

_lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
_path = core.function(_lib, "proc_pidpath", c_int, c_int, c_void_p, c_uint32)
_info = core.function(
    *(_lib, "proc_pidinfo", c_int),
    *(c_int, c_int, c_uint64, c_void_p, c_int),
)
_list = core.function(_lib, "proc_listallpids", c_int, c_void_p, c_int)
_answers_for = core.function(
    _lib, "responsibility_get_pid_responsible_for_pid", c_int, c_int
)
_services = core.library("CoreServices")
_default = core.function(
    *(_services, "LSCopyDefaultApplicationURLForURL", c_void_p),
    *(c_void_p, c_uint32, c_void_p),
)
core.library("AppKit")


class _About(ctypes.Structure):
    """``proc_bsdinfo`` of macOS."""

    _fields_ = [
        *((name, c_uint32) for name in ("flags", "status", "xstatus", "pid", "ppid")),
        ("ids", c_uint32 * 7),
        *(("command", c_char * 16), ("name", c_char * 32)),
        ("files", c_uint32 * 5),
        ("nice", c_int32),
        *(("began", c_uint64), ("began_us", c_uint64)),
    ]


class _Work(ctypes.Structure):
    """``proc_taskinfo`` of macOS."""

    _fields_ = [("sizes", c_uint64 * 2), ("user", c_uint64), ("system", c_uint64)] + [
        *(("threads", c_uint64 * 2), ("counts", c_int32 * 12)),
    ]


class _Timebase(ctypes.Structure):
    _fields_ = [("number", c_uint32), ("by", c_uint32)]


_timebase = _Timebase()
_lib.mach_timebase_info(ctypes.byref(_timebase))
# A tick of the clock of the computer.
TICK_S = _timebase.number / max(1, _timebase.by) / 1e9


def _asked(process: int, what: int, about: ctypes.Structure) -> bool:
    size = ctypes.sizeof(about)
    return _info(process, what, 0, ctypes.byref(about), size) == size


def path(process: int) -> str:
    said = ctypes.create_string_buffer(_LONGEST_PATH)
    if _path(process, said, _LONGEST_PATH) <= 0:
        return ""
    return said.value.decode("utf-8", "replace")


def app_of(program: str) -> str:
    """The outermost ``.app`` a program lies in; empty for one outside of any."""
    parts = Path(program).parts
    for number, part in enumerate(parts):
        if part.lower().endswith(".app"):
            return str(Path(*parts[: number + 1]))
    return ""


def parent(process: int) -> int:
    about = _About()
    return about.ppid if _asked(process, _ABOUT, about) else 0


def began(process: int) -> float:
    """When it was started, in seconds since 1970; 0 when it does not run."""
    about = _About()
    if not _asked(process, _ABOUT, about):
        return 0.0
    return about.began + about.began_us / 1e6


def running() -> list[int]:
    room = _list(None, 0) + 64
    found = (c_int * room)()
    count = _list(found, ctypes.sizeof(found))
    return [process for process in found[: max(0, count)] if process > 0]


def running_from(app: str) -> set[int]:
    """The main processes of an app, or of a program that is no app."""
    inside = str(Path(app) / "Contents" / "MacOS") if app.endswith(".app") else app
    return {
        process
        for process in running()
        if (there := path(process))
        and (there == app or str(Path(there).parent) == inside)
    }


def lineage(process: int) -> list[int]:
    """The process, the one that started it, and so on up to the first."""
    found = []
    while process > 1 and process not in found:
        found.append(process)
        process = parent(process)
    return found


def session(process: int) -> int:
    """The session it belongs to, as a terminal or a script of the creature opens one."""
    try:
        return os.getsid(process)
    except OSError:
        return 0


def worked_s(process: int) -> float:
    """How long the processor has worked for it."""
    work = _Work()
    if not _asked(process, _WORK, work):
        return 0.0
    return (work.user + work.system) * TICK_S


def end(process: int) -> None:
    try:
        os.kill(process, signal.SIGTERM)
    except OSError:
        return


def ask_to_quit(process: int) -> bool:
    """What Quit in the Dock does: a program with unsaved work asks about it."""
    app = core.send(
        "NSRunningApplication",
        "runningApplicationWithProcessIdentifier:",
        c_void_p,
        c_int(process),
    )
    return bool(app and core.send(app, "terminate", c_bool))


def default_app(thing: str) -> str:
    """The app the user opens an address or a file with; empty when there is none."""
    with core.owned(core.url_of(thing)) as url:
        if not url:
            return ""
        with core.owned(_default(url, _ANY_ROLE, None)) as app:
            return core.path_of(app).rstrip("/")


def answers_for(process: int) -> int:
    """The program in whose name this one works, such as an app for its web pages."""
    if _answers_for is None:
        return process
    return _answers_for(process) or process


def answering() -> str:
    """The program that answers to macOS for what this process does."""
    return path(answers_for(os.getpid()))


def asker() -> str:
    """The app in whose name macOS asks the user for a permission of this process."""
    program = answering()
    return Path(app_of(program) or program).stem if program else ""
