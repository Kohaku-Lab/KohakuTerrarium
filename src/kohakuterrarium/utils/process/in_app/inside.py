"""What runs in the process that the app on a phone starts for a piece of Python code.

It gets one order from :mod:`.outside` over a socket, and is made to look to the code as
``python -c`` does on a computer. It needs nothing of KT.
"""

import atexit
import faulthandler
import io
import json
import os
import signal
import socket
import struct
import sys
import threading
import warnings

_QUIET = (
    DeprecationWarning,
    PendingDeprecationWarning,
    ImportWarning,
    ResourceWarning,
)
_CRASHES = ("SIGSEGV", "SIGBUS", "SIGABRT", "SIGFPE", "SIGILL")


def main(number: int) -> None:
    """Take the order that comes over the socket ``number``, and end with its code."""
    link = socket.socket(fileno=number)
    # What the code starts is ended together with it.
    os.setsid()
    link.sendall(json.dumps({"pid": os.getpid()}).encode() + b"\n")
    order, output = _receive(link)
    _look_like_a_program(order, output)
    code = _run(order["code"])
    link.sendall(json.dumps({"code": code}).encode() + b"\n")
    # The other side ends this process, so that Android takes it for no crash.
    link.recv(1)
    os._exit(code)


def _receive(link: socket.socket) -> tuple[dict, int]:
    """The order and the file its output goes to; ends the process when none comes."""
    head, files, _, _ = socket.recv_fds(link, 4, 1)
    if not head:
        os._exit(0)
    with link.makefile("rb") as rest:
        head += rest.read(4 - len(head))
        return json.loads(rest.read(struct.unpack("!I", head)[0])), files[0]


def _look_like_a_program(order: dict, output: int) -> None:
    nothing = os.open(os.devnull, os.O_RDONLY)
    for source, target in ((nothing, 0), (output, 1), (output, 2)):
        os.dup2(source, target)
    for number in (nothing, output):
        os.close(number)
    sys.stdin = open(0, encoding="utf-8", closefd=False)
    sys.stdout, sys.stderr = (_writer(number) for number in (1, 2))
    sys.__stdin__, sys.__stdout__, sys.__stderr__ = sys.stdin, sys.stdout, sys.stderr
    # Android tells the user of a crash that its own handlers see, and refuses to start
    # the process again after two.
    for name in _CRASHES:
        signal.signal(getattr(signal, name), signal.SIG_DFL)
    faulthandler.enable(2)
    # The app starts Python without the filters that a program has.
    for category in _QUIET:
        warnings.simplefilter("ignore", category)
    warnings.filterwarnings("default", category=DeprecationWarning, module="__main__")
    os.environ.clear()
    os.environ.update(order["env"])
    os.chdir(order["cwd"])
    sys.path.insert(0, "")
    sys.argv = ["-c"]


def _writer(number: int) -> io.TextIOWrapper:
    raw = open(number, "wb", buffering=0, closefd=False)
    return io.TextIOWrapper(
        raw, encoding="utf-8", errors="backslashreplace", write_through=True
    )


def _run(code: str) -> int:
    """Run ``code`` as the main module; the exit code that a program would have."""
    main_module = type(sys)("__main__")
    sys.modules["__main__"] = main_module
    ended = 0
    try:
        exec(compile(code, "<string>", "exec"), main_module.__dict__)
    except SystemExit as end:
        ended = _status(end.code)
    except BaseException as error:
        trace = error.__traceback__
        # The first frame is this one.
        sys.excepthook(type(error), error, trace and trace.tb_next)
        ended = 1
    threading._shutdown()
    atexit._run_exitfuncs()
    return ended


def _status(code: object) -> int:
    if code is None:
        return 0
    if isinstance(code, int):
        return code & 0xFF
    print(code, file=sys.stderr)
    return 1


__all__ = ["main"]
