"""An endpoint store, and plugins and workers written the way a user configures them."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.mcp_server.endpoint import EndpointStore

HELD_PLUGIN = """
import asyncio
from kohakuterrarium.modules.plugin.base import BasePlugin

class Held(BasePlugin):
    name = "held"

    async def on_load(self, context):
        self.root = context.working_dir
        (self.root / "entered").touch()
        try:
            while not (self.root / "release-startup").exists():
                await asyncio.sleep(0.01)
        except asyncio.CancelledError:
            (self.root / "cancelled").touch()
            raise

    async def on_unload(self):
        (self.root / "cleaning").touch()
        while not (self.root / "release-cleanup").exists():
            await asyncio.sleep(0.01)
        if (self.root / "fail-cleanup").exists():
            raise OSError("cleanup failed")
        (self.root / "unloaded").touch()
"""


@pytest.fixture
def store(tmp_path):
    """The endpoint records of one KT configuration folder."""
    return EndpointStore(tmp_path / "home")


@pytest.fixture
def write_plugin(tmp_path):
    """Write a plugin class to a file; return the entry that configures it."""

    def write(name: str, source: str) -> dict:
        path = tmp_path / f"{name}.py"
        path.write_text(source, encoding="utf-8")
        return {
            "name": name,
            "type": "custom",
            "module": str(path),
            "class": name.capitalize(),
        }

    return write


@pytest.fixture
def held(tmp_path, write_plugin):
    """A plugin that waits for a file to load and for another to unload.

    Its marks ``entered``, ``cancelled``, ``cleaning`` and ``unloaded`` appear
    in the workspace; ``fail-cleanup`` there makes the unload fail.
    """
    names = (
        "entered",
        "cancelled",
        "cleaning",
        "unloaded",
        "release-startup",
        "release-cleanup",
        "fail-cleanup",
    )
    marks = {name.replace("-", "_"): tmp_path / name for name in names}
    yield SimpleNamespace(entry=write_plugin("held", HELD_PLUGIN), **marks)
    marks["release_startup"].touch()
    marks["release_cleanup"].touch()


@pytest.fixture
def worker(tmp_path):
    """Write the definition of a delegate; return the ``delegation`` table naming it."""

    def write(kind: str = "creature", **settings) -> dict:
        path = tmp_path / f"{kind}.json"
        data = {"name": "worker", "tools": [], **settings}
        if kind == "creature":
            data = {
                "input": {"type": "none"},
                "output": {"type": "none"},
                "compact": {"enabled": False},
                **data,
            }
        path.write_text(json.dumps(data), encoding="utf-8")
        return {"worker": {"kind": kind, "config": str(path)}}

    return write
