"""What KT does beside a session it has open leaves the session's file alone."""

from contextlib import closing

import pytest

from kohakuterrarium.session.migrations import latest_readable_version
from kohakuterrarium.session.migrations.v4.copying import copy_database
from kohakuterrarium.session.repair.check import is_sound
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.fork import perform_fork
from kohakuterrarium.studio.persistence.import_file import import_session_file
from kohakuterrarium.terrarium.drive.store.store import open_session_drive_repository
from tests.helpers.other_process import events_on_disk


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


@pytest.mark.parametrize(
    "act", [_bind_drives, _look_for_the_newest, _look_through, _copy, _bring_in]
)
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
