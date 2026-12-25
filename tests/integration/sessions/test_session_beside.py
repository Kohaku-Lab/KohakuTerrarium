"""What KT does beside a session it has open leaves the session's file alone."""

import sqlite3
import sys
from contextlib import closing
from functools import partial

import pytest

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.session.migrations import latest_readable_version
from kohakuterrarium.session.migrations.v4.copying import copy_database
from kohakuterrarium.session.repair.check import is_sound
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.fork import perform_fork
from kohakuterrarium.studio.persistence.files.bring_in import import_session_file
from kohakuterrarium.studio.sessions.live.registry import LiveSessions
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.store.store import (
    SqliteDriveRepository,
    open_session_drive_repository,
)
from kohakuterrarium.utils.file.hold import FileHold
from tests.helpers.system.other_process import events_on_disk, rows_on_disk


def _bind_drives(store, folder):
    open_session_drive_repository(store)


def _look_for_the_newest(store, folder):
    latest_readable_version(store.path)


def _look_through(store, folder):
    assert is_sound(folder / "s.kohakutr")


def _copy(store, folder):
    copy_database(folder / "s.kohakutr", folder / "copy.db")


def _bring_in(store, folder):
    import_session_file(folder / "s.kohakutr", folder / "elsewhere")


def _read_it(store, folder):
    """As a search of a creature through this folder does."""
    (folder / "s.kohakutr").read_bytes()


def _read_all_of_it(store, folder):
    for file in folder.glob("s.kohakutr*"):
        file.read_bytes()


ACTS = [_bind_drives, _look_for_the_newest, _look_through, _copy, _bring_in]
# Only Linux has a lock that outlasts this.
if sys.platform != "darwin":
    ACTS.append(_read_it)
if sys.platform == "linux":
    ACTS.append(_read_all_of_it)


@pytest.mark.parametrize("act", ACTS)
def test_another_program_does_not_part_a_live_session_from_its_file(tmp_path, act):
    path = tmp_path / "s.kohakutr"
    with closing(SessionStore(path)) as store:
        store.append_event("a", "user_message", {"content": "one"})
    with closing(SessionStore(path)) as store:
        act(store, tmp_path)
        assert events_on_disk(path) == 1
        store.append_event("a", "user_message", {"content": "two"})
        assert events_on_disk(path) == 2
    assert events_on_disk(path) == 2
    path.unlink()


def test_a_fork_is_whole_for_another_program_at_once(tmp_path):
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        store.append_event("a", "user_message", {"content": "one"})
        target = tmp_path / "fork.kohakutr"
        with closing(perform_fork(store, str(target), at_event_id=1)) as child:
            assert events_on_disk(target) == 1
            child.append_event("a", "user_message", {"content": "two"})
            assert events_on_disk(target) == 2


def _drives(path):
    drives = SqliteDriveRepository(path)
    return partial(_new_drive, drives), "drives", drives.close_blocking


async def _new_drive(drives, title):
    user = ActorRef("user", "u")
    request = CreateDriveRequest(
        "generic", title, "creature", "a", user, "creature", user
    )
    await drives.create_drive(request, actor=user, graph_id="g")


def _waiting_messages(path):
    shelf = MessageShelf(path)

    async def put(text):
        shelf.put("line", {"text": text})

    return put, "waiting", shelf.close


def _running_sessions(path):
    sessions = LiveSessions(path)

    async def add(name):
        sessions.add(path.with_name(name), session_id=name, session_dir="", boot_id="b")

    return add, "live", sessions.close


@pytest.mark.skipif(sys.platform == "darwin", reason="only Linux has such a lock")
@pytest.mark.parametrize("kind", [_drives, _waiting_messages, _running_sessions])
async def test_a_reader_here_does_not_part_other_open_files(tmp_path, kind):
    path = tmp_path / "file.db"
    write, table, close = kind(path)
    try:
        await write("one")
        path.read_bytes()
        assert rows_on_disk(path, table) == 1
        await write("two")
        assert rows_on_disk(path, table) == 2
    finally:
        close()
    assert rows_on_disk(path, table) == 2


def test_a_file_without_a_write_ahead_log_can_still_be_written(tmp_path):
    path = tmp_path / "plain.db"
    with closing(sqlite3.connect(path, timeout=0)) as db:
        db.execute("CREATE TABLE events (x)")
        db.commit()
        with closing(FileHold(path)) as hold:
            hold.take()
            db.execute("INSERT INTO events VALUES (1)")
            db.commit()
    assert events_on_disk(path) == 1
