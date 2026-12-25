"""A computer that has nothing to open sounds and videos with, and where KT gets it."""

import hashlib
import importlib
import io
import os
import shutil
import sys
import threading
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from importlib.machinery import PathFinder
from pathlib import Path

import pytest

from kohakuterrarium.core.given.played.converter import here
from kohakuterrarium.utils.fetching.wheels import PYTHON, Wheel, system
from tests.helpers.network.local_http import LocalHTTPServer

_INIT = """\
import sys
__file__ = {init!r}
__path__.append({folder!r})
with open(__file__, encoding="utf-8") as source:
    exec(compile(source.read(), __file__, "exec"))
for _name, _module in list(sys.modules.items()):
    if _name.startswith("av.") and _name.count(".") == 1:
        globals()[_name[3:]] = _module
"""


class _OnlyFetched:
    """Finds ``av`` where KT unpacked it, not where the tests have it."""

    def find_spec(self, name, path=None, target=None):
        if name != "av":
            return None
        fetched = [one for one in sys.path if Path(one).name.startswith("av-")]
        if (found := PathFinder.find_spec("av", fetched)) is None:
            raise ModuleNotFoundError("No module named 'av'", name="av")
        return found


def _wheel_of_av() -> bytes:
    """A small wheel whose ``av`` is the one the tests have."""
    real = Path(pytest.importorskip("av").__path__[0])
    text = _INIT.format(init=str(real / "__init__.py"), folder=str(real))
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        archive.writestr("av/__init__.py", text)
    return made.getvalue()


class Index:
    """The Python index; it answers with an error unless it ``is_up``."""

    def __init__(self) -> None:
        self.is_up = True
        self.wheel = _wheel_of_av()


def _handler(index: Index) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = index.wheel if index.is_up else b""
            self.send_response(200 if index.is_up else 503)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args) -> None:
            pass

    return Handler


@contextmanager
def nothing_opens(monkeypatch) -> Iterator[Index]:
    """Neither PyAV nor ffmpeg is there, and PyAV can be downloaded from the index."""
    index = Index()
    monkeypatch.delitem(sys.modules, "av")
    monkeypatch.setattr(sys, "meta_path", [_OnlyFetched(), *sys.meta_path])
    monkeypatch.setattr(sys, "path", list(sys.path))
    importlib.invalidate_caches()
    folders = os.environ["PATH"].split(os.pathsep)
    without = [one for one in folders if shutil.which("ffmpeg", path=one) is None]
    monkeypatch.setenv("PATH", os.pathsep.join(without))
    server = LocalHTTPServer(("127.0.0.1", 0), _handler(index))
    wheel = Wheel(
        f"http://127.0.0.1:{server.server_port}/av.whl",
        hashlib.sha256(index.wheel).hexdigest(),
        28_000_000,
    )
    files = {f"{python}-{system()}": wheel for python in (PYTHON, "cp311")}
    monkeypatch.setattr(here, "PYAV", files)
    serving = threading.Thread(target=server.serve_forever, daemon=True)
    serving.start()
    try:
        yield index
    finally:
        server.shutdown()
        server.server_close()


__all__ = ["Index", "nothing_opens"]
