"""The list of servers that are machines by SSH."""

import errno
import json
from pathlib import Path

import pytest

from kohakuterrarium.machines.by_ssh import holding, servers
from kohakuterrarium.machines.by_ssh.errors import ServerError
from kohakuterrarium.machines.by_ssh.record import Server, ServerFile
from kohakuterrarium.utils.file import atomic


class _Kept:
    def __init__(self, server, *_):
        self.server = server

    def start(self): ...

    async def stop(self): ...

    def to_dict(self):
        return {"id": self.server.id}


async def test_a_list_that_cannot_be_read_is_not_written_over(tmp_path, monkeypatch):
    """Fault: the next server that is added is the only one left."""
    path = tmp_path / "ssh.json"
    ServerFile(path).write([Server("1", "me@one", "one")], [])
    monkeypatch.setattr(servers, "keep", _Kept)
    monkeypatch.setattr(holding, "_SETTLE_S", 0)
    monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
    real, held = Path.open, True

    def opened(self, *args, **kwargs):
        if held and self == path:
            raise PermissionError(errno.EACCES, "Permission denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opened)
    known = servers.SshServers(None, path=path)
    await known.start()
    with pytest.raises(ServerError) as told:
        await known.add("me@two")
    assert told.value.code == "list_unread"
    held = False
    await known.add("me@two")
    await known.stop()
    saved = json.loads(path.read_text(encoding="utf-8"))["servers"]
    assert [one["text"] for one in saved] == ["me@one", "me@two"]
