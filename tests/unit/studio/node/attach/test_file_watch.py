"""Watching a folder: what the viewer is told."""

import sys
from types import SimpleNamespace

from kohakuterrarium.studio.node.attach.file_watch import watch_directory


async def test_what_git_and_builds_write_is_not_told(monkeypatch, tmp_path):
    written = (".git/HEAD", "__pycache__/x.pyc", "node_modules/p.js", "real.txt")

    async def awatch(_root, **_options):
        yield [(1, str(tmp_path / name)) for name in written]

    monkeypatch.setitem(sys.modules, "watchfiles", SimpleNamespace(awatch=awatch))
    told = []

    async def send(frame):
        told.append(frame)

    await watch_directory(str(tmp_path), SimpleNamespace(send=send))
    assert told[0]["type"] == "ready"
    (change,) = [frame for frame in told if frame["type"] == "change"]
    assert [one["path"] for one in change["changes"]] == ["real.txt"]
