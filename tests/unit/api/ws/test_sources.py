"""The marks of ``/ws/changes`` for what a list shows and no session file tells."""

import subprocess
import sys
from types import SimpleNamespace

from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.ws.sources import (
    BROKEN_OFF,
    FOLDERS,
    LINKS,
    SAVED,
    Marks,
    Shown,
)

HOLDS = """
import os, sys
from kohakuterrarium.utils.file.lock import FileLock
lock = FileLock(sys.argv[1])
lock.acquire()
print("holds", flush=True)
sys.stdin.read()
os._exit(1)
"""


async def test_a_mark_moves_with_what_no_session_file_tells(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    sessions, work = tmp_path / "sessions", tmp_path / "work"
    for folder in (sessions, work, tmp_path / "config"):
        folder.mkdir()
    file = sessions / "cats.kohakutr"
    file.write_bytes(b"")
    state = SimpleNamespace()
    caller = SimpleNamespace(
        folders=SessionFolders(sessions),
        shown=Shown({"open_sessions": {str(work)}}, {"cats"}),
        websocket=SimpleNamespace(app=SimpleNamespace(state=state)),
    )

    async def moved(before):
        now = {
            source: await Marks(caller, 0, [source]).of((source,)) for source in before
        }
        assert None not in now.values()
        changed = {source for source in before if now[source] != before[source]}
        before.update(now)
        return changed

    marks = dict.fromkeys((BROKEN_OFF, FOLDERS, LINKS, SAVED))
    await moved(marks)
    assert await moved(marks) == set()

    work.rmdir()
    assert await moved(marks) == {FOLDERS}
    (tmp_path / "config" / "link.db").write_bytes(b"key")
    assert await moved(marks) == {LINKS}

    other = subprocess.Popen(
        [sys.executable, "-c", HOLDS, f"{file}.lock"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        assert other.stdout.readline().strip() == b"holds"
        assert BROKEN_OFF in await moved(marks)
    finally:
        other.communicate(timeout=60)
    # Nothing is written when a process ends that way.
    assert await moved(marks) == {BROKEN_OFF}

    state.restore_task = SimpleNamespace(done=lambda: False)
    assert await moved(marks) == {BROKEN_OFF}
