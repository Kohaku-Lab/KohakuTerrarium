"""Watching a folder: what the viewer is told."""

import sys
import types

from kohakuterrarium.studio.node.attach import file_watch as ww_mod


class _FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def send(self, data):
        self.sent.append(data)


class TestWorkspaceWatch:
    async def test_non_directory(self, tmp_path):
        ws = _FakeWebSocket()
        await ww_mod.watch_directory(str(tmp_path / "ghost"), ws)
        assert any(s["type"] == "error" for s in ws.sent)

    async def test_skips_hidden_and_build_dirs(self, monkeypatch, tmp_path):
        async def _awatch(root, **kw):
            yield [
                (1, str(tmp_path / ".git" / "HEAD")),
                (1, str(tmp_path / "__pycache__" / "x.pyc")),
                (1, str(tmp_path / "node_modules" / "p.js")),
                (1, str(tmp_path / "real.txt")),
            ]

        fake_module = types.ModuleType("watchfiles")
        fake_module.awatch = _awatch
        monkeypatch.setitem(sys.modules, "watchfiles", fake_module)

        ws = _FakeWebSocket()
        await ww_mod.watch_directory(str(tmp_path), ws)
        assert ws.sent[0]["type"] == "ready"
        changes = [s for s in ws.sent if s["type"] == "change"]
        assert changes
        paths = [c["path"] for c in changes[0]["changes"]]
        assert paths == ["real.txt"]
