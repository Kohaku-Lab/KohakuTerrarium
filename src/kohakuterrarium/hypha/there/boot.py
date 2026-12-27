"""The first code at the other place: takes KT's modules from the line into memory.

It is executed as text by a bare Python, so it names nothing of KT until its importer
stands. ``started`` is the first frame after it: the modules everybody needs.
"""

import importlib.abc
import importlib.util
import json
import os
import struct
import sys
import threading
import zlib

WAIT_S = 60


class Wire:
    """The two pipes of the line, kept from everything else that runs here."""

    def __init__(self):
        self._in = os.fdopen(os.dup(0), "rb")
        self._out = os.fdopen(os.dup(1), "wb", 0)
        nothing = os.open(os.devnull, os.O_RDWR)
        os.dup2(nothing, 0)
        os.dup2(nothing, 1)
        os.close(nothing)
        self._lock = threading.Lock()

    def read(self, size):
        return self._in.read(size)

    def write(self, data):
        with self._lock:
            view = memoryview(data)
            while view:
                view = view[self._out.write(view) :]


class Sent(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Imports what KT has sent and asks for what it has not."""

    def __init__(self, wire, sources):
        self.wire = wire
        self.sources = sources
        self.ours = {"kohakuterrarium", "yaml", "aiofiles"}
        self._asked = {}

    def take(self, sources, answers):
        """KT has answered for the module ``answers``."""
        self.sources.update(sources)
        if answers in self._asked:
            self._asked[answers].set()

    def give_up(self):
        """Nothing will be answered any more."""
        for waiting in list(self._asked.values()):
            waiting.set()

    def fetch(self, name):
        """Have ``name`` and all it imports here at once, before it is imported."""
        if name.split(".")[0] in self.ours and name not in self.sources:
            self._ask(name)

    def _ask(self, name):
        told = self._asked.get(name)
        if told is None:
            told = self._asked[name] = threading.Event()
            head = json.dumps({"want": name}).encode()
            self.wire.write(struct.pack(">II", len(head), 0) + head)
        told.wait(WAIT_S)

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] not in self.ours:
            return None
        if name not in self.sources:
            self._ask(name)
        found = self.sources.get(name)
        if not found:
            return None
        return importlib.util.spec_from_loader(
            name, self, origin="kt:" + name, is_package=found[0]
        )

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name = module.__name__
        is_package, source = self.sources[name]
        end = "/__init__.py" if is_package else ".py"
        module.__file__ = "/kohakuterrarium-sent/" + name.replace(".", "/") + end
        exec(compile(source, module.__file__, "exec"), module.__dict__)

    def get_source(self, name):
        found = self.sources.get(name)
        return found[1] if found else None


def started():
    wire = Wire()
    head, body = struct.unpack(">II", wire.read(8))
    wire.read(head)
    sent = Sent(wire, json.loads(zlib.decompress(wire.read(body))))
    sys.meta_path.insert(0, sent)
    from kohakuterrarium.utils.logging import log_nowhere

    log_nowhere()
    from kohakuterrarium.hypha.there.hand import run

    run(wire, sent)


started()
