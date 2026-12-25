"""The sound of single programs, from Core Audio; macOS 14.2 is the first to give it."""

import ctypes
import threading
from collections import deque
from ctypes import (
    POINTER,
    c_bool,
    c_double,
    c_int,
    c_int32,
    c_uint32,
    c_uint64,
    c_void_p,
)

from kohakuterrarium.computer.macos.hand.system import core, processes
from kohakuterrarium.computer.sound.mixing import (
    ProgramEndedError,
    Timeline,
    from_floats,
)
from kohakuterrarium.computer.sound.takes import RATE, SoundError

NOT_ALLOWED = (
    "macOS does not let KohakuTerrarium hear programs yet. Only the user can change that: "
    "in System Settings > Privacy & Security > Screen & System Audio Recording they "
    "switch on {app}"
)
ASKING = (
    "macOS asks the user now whether KohakuTerrarium may hear programs; record again "
    "once they have answered"
)
FAILED = "macOS gave no sound ({what}: {status})"
_SYSTEM, _GLOBAL, _MAIN = 1, "glob", 0
_ALLOWED, _REFUSED = 0, 1
_HOST_TIME = 1 << 1

_audio = core.library("CoreAudio")
_address = (c_uint32, c_void_p, c_uint32, c_void_p)
_size_of = core.function(
    _audio, "AudioObjectGetPropertyDataSize", c_int32, *_address, c_void_p
)
_get = core.function(
    _audio, "AudioObjectGetPropertyData", c_int32, *_address, c_void_p, c_void_p
)
_set = core.function(
    _audio, "AudioObjectSetPropertyData", c_int32, *_address, c_uint32, c_void_p
)
_make_tap = core.function(
    _audio, "AudioHardwareCreateProcessTap", c_int32, c_void_p, POINTER(c_uint32)
)
_end_tap = core.function(_audio, "AudioHardwareDestroyProcessTap", c_int32, c_uint32)
_make_device = core.function(
    _audio, "AudioHardwareCreateAggregateDevice", c_int32, c_void_p, POINTER(c_uint32)
)
_end_device = core.function(
    _audio, "AudioHardwareDestroyAggregateDevice", c_int32, c_uint32
)
_make_call = core.function(
    *(_audio, "AudioDeviceCreateIOProcID", c_int32),
    *(c_uint32, c_void_p, c_void_p, POINTER(c_void_p)),
)
_end_call = core.function(
    _audio, "AudioDeviceDestroyIOProcID", c_int32, c_uint32, c_void_p
)
_start = core.function(_audio, "AudioDeviceStart", c_int32, c_uint32, c_void_p)
_stop = core.function(_audio, "AudioDeviceStop", c_int32, c_uint32, c_void_p)
_may = core.function(
    core.library("TCC", core.PRIVATE), "TCCAccessPreflight", c_int, c_void_p, c_void_p
)


class _Property(ctypes.Structure):
    _fields_ = [("name", c_uint32), ("scope", c_uint32), ("element", c_uint32)]


class _Buffers(ctypes.Structure):
    """``AudioBufferList`` with its first buffer, which holds both channels."""

    class _First(ctypes.Structure):
        _fields_ = [("channels", c_uint32), ("size", c_uint32), ("data", c_void_p)]

    _fields_ = [("count", c_uint32), ("first", _First)]


class _Time(ctypes.Structure):
    """``AudioTimeStamp``."""

    _fields_ = [
        *(("sample", c_double), ("host", c_uint64), ("rate", c_double)),
        *(("word", c_uint64), ("film", c_uint64 * 3), ("valid", c_uint32)),
        ("rest", c_uint32),
    ]


_Call = ctypes.CFUNCTYPE(
    *(c_int32, c_uint32, POINTER(_Time), POINTER(_Buffers), POINTER(_Time)),
    *(c_void_p, c_void_p, c_void_p),
)


def _number(name: str) -> int:
    return int.from_bytes(name.encode("ascii"), "big")


def _property(name: str) -> _Property:
    return _Property(_number(name), _number(_GLOBAL), _MAIN)


def _read(thing: int, name: str, into) -> bool:
    size = c_uint32(ctypes.sizeof(into))
    where = ctypes.byref(_property(name))
    return not _get(thing, where, 0, None, ctypes.byref(size), ctypes.byref(into))


def _write(thing: int, name: str, value) -> int:
    where = ctypes.byref(_property(name))
    return _set(thing, where, 0, None, ctypes.sizeof(value), ctypes.byref(value))


def programs() -> dict[int, int]:
    """The process of each program that has to do with sound, by its number there."""
    size, where = c_uint32(), _property("prs#")
    if _size_of(_SYSTEM, ctypes.byref(where), 0, None, ctypes.byref(size)):
        return {}
    found = (c_uint32 * (size.value // ctypes.sizeof(c_uint32)))()
    if not found or not _read(_SYSTEM, "prs#", found):
        return {}
    processes_of = {number: c_int32() for number in found if number}
    return {
        number: process.value
        for number, process in processes_of.items()
        if _read(number, "ppid", process)
    }


class ProgramSound:
    """What one program plays, by its number of :func:`programs`; it is heard as before."""

    def __init__(self, program: int) -> None:
        self._line = Timeline()
        # each piece with the time of the clock of the computer
        self._came: deque[tuple[int, bytes]] = deque()
        self._tap, self._device = c_uint32(), c_uint32()
        self._called, self._call = _Call(self._take_in), c_void_p()
        try:
            with core.pool():
                self._open(program)
        except BaseException:
            self.close()
            raise

    @property
    def until(self) -> float:
        return self._line.until

    def take(self) -> bytes:
        """What came since the last call; empty when there is nothing yet."""
        if not self._came:
            return self._line.quiet()
        ticks, sound = self._came.popleft()
        begins = ticks * processes.TICK_S if ticks else None
        return self._line.placed(from_floats(sound), begins)

    def close(self) -> None:
        if self._call:
            _stop(self._device, self._call)
            _end_call(self._device, self._call)
        if self._device:
            _end_device(self._device)
        if self._tap:
            _end_tap(self._tap)
        self._call, self._tap, self._device = c_void_p(), c_uint32(), c_uint32()

    def _open(self, program: int) -> None:
        empty = core.send("CATapDescription", "alloc", c_void_p)
        with core.numbers([program] if program else []) as alone:
            mix = "initStereoMixdownOfProcesses:", c_void_p, c_void_p(alone)
            wanted = core.send(empty, *mix)
        with core.owned(wanted):
            core.send(wanted, "setPrivate:", None, c_bool(True))
            if status := _make_tap(wanted, ctypes.byref(self._tap)):
                if program and program not in programs():
                    raise ProgramEndedError("the program has ended")
                raise SoundError(FAILED.format(what="tap", status=status))
            uid = core.send(core.send(wanted, "UUID", c_void_p), "UUIDString", c_void_p)
            tap = {"uid": core.text_of(uid), "drift": True}
        device = {"name": "KohakuTerrarium", "uid": f"kt-hears-{tap['uid']}"}
        device |= {"private": True, "tapautostart": False, "taps": [tap]}
        with core.owned(core.made(device)) as about:
            _check("device", _make_device(about, ctypes.byref(self._device)))
        _check("rate", _write(self._device, "nsrt", c_double(RATE)))
        # here macOS asks the user, when it never has, and waits for the answer
        made = _make_call(self._device, self._called, None, ctypes.byref(self._call))
        if made or not self._is_allowed():
            raise SoundError(NOT_ALLOWED.format(app=processes.asker()))
        _check("start", _start(self._device, self._call))

    def _is_allowed(self) -> bool:
        """Only one who may hear the tap may change what it is."""
        about = c_void_p()
        if not _read(self._tap, "tdsc", about):
            return False
        with core.owned(about.value):
            return not _write(self._tap, "tdsc", about)

    def _take_in(self, _device, _now, sound, at, _out, _out_at, _with) -> int:
        """Called by Core Audio, in a thread of its own that must not wait."""
        there = sound.contents
        if there.count and there.first.data:
            when = at.contents.host if at.contents.valid & _HOST_TIME else 0
            piece = ctypes.string_at(there.first.data, there.first.size)
            self._came.append((when, piece))
        return 0


def _check(what: str, status: int) -> None:
    if status:
        raise SoundError(FAILED.format(what=what, status=status))


_asked = threading.Event()


def ask_first() -> None:
    """Raise ``SoundError`` when the user has refused, or is being asked just now."""
    with core.owned(core.made_string("kTCCServiceAudioCapture")) as service:
        said = _may(service, None) if _may is not None else _ALLOWED
    if said == _REFUSED:
        raise SoundError(NOT_ALLOWED.format(app=processes.asker()))
    if said != _ALLOWED and not _asked.is_set():
        _asked.set()
        threading.Thread(target=_ask, daemon=True).start()
        raise SoundError(ASKING)


def _ask() -> None:
    """Have macOS ask the user, which it does at the first try."""
    try:
        ProgramSound(0).close()
    except SoundError:
        return
