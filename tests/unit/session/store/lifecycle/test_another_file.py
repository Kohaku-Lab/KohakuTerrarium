"""Another file comes to the path of an open session.

A drive is mounted anew, or a copy is put in the place of the file. What was committed
is then in a file that nobody finds.
"""

import os
import shutil
import tempfile
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.aside import kept_aside
from kohakuterrarium.studio.persistence.kept_aside import bring_back_kept
from tests.helpers.system.drive_away import errors_as_text, kill_open_files

if os.name == "nt":
    import _winapi


@pytest.fixture(autouse=True)
def temporary(tmp_path, monkeypatch):
    (tmp_path / "temporary").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temporary"))


def _say(store, *numbers):
    for number in numbers:
        store.append_event("p", "user_message", {"content": f"{number}"})


def _session(path, session_id, *numbers):
    path.parent.mkdir(exist_ok=True)
    store = SessionStore(path)
    store.init_meta(session_id, "agent", "", "", ["p"])
    _say(store, *numbers)
    return store


def _said(path):
    with closing(SessionStore(path)) as store:
        said = [int(event["content"]) for event in store.get_events("p")]
        return said, store.state.get("p:n")


class _Place:
    """The path of a session, which leads to one folder or to another."""

    def __init__(self, root):
        self.path = root / "drive" / "s.kohakutr"

    def lead_to(self, folder):
        drive = self.path.parent
        if os.path.lexists(drive):
            os.rmdir(drive) if os.name == "nt" else os.unlink(drive)
        if folder is not None:
            if os.name == "nt":
                _winapi.CreateJunction(str(folder), str(drive))
            else:
                os.symlink(folder, drive)


def _copy(first, second):
    shutil.copytree(first, second)


def _copy_without_log(first, second):
    second.mkdir()
    shutil.copy(first / "s.kohakutr", second)


def _empty(first, second):
    second.mkdir()
    (second / "s.kohakutr").touch()


@pytest.mark.parametrize(
    ("make", "how"),
    [
        (_copy, "at once"),
        (_copy_without_log, "at once"),
        (_empty, "at once"),
        (_copy, "away before"),
        (_copy, "away and dead"),
    ],
)
def test_an_earlier_state_gets_everything(tmp_path, make, how):
    place = _Place(tmp_path)
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    place.lead_to(first)
    store = _session(place.path, "one", 0, 1)
    store.state["p:n"] = 1
    store.checkpoint()
    make(first, second)
    _say(store, 2, 3)
    store.state["p:n"] = 3
    store.flush()
    with errors_as_text():
        if how != "at once":
            if how == "away and dead":
                kill_open_files(first)
            place.lead_to(None)
            _say(store, 4)
            store.flush_or_hold()
            assert store.unsaved_since is not None
        place.lead_to(second)
        _say(store, 5)
        store.flush()
    assert store.unsaved_since is None
    store.close()
    said = [0, 1, 2, 3, 5] if how == "at once" else [0, 1, 2, 3, 4, 5]
    assert _said(second / "s.kohakutr") == (said, 3)
    assert not kept_aside()


@pytest.mark.parametrize("other", ["another session", "one that went on"])
def test_a_file_that_is_no_earlier_state_stays_as_it_is(tmp_path, other):
    place = _Place(tmp_path)
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    place.lead_to(first)
    store = _session(place.path, "one", 0, 1)
    store.checkpoint()
    if other == "another session":
        _session(second / "s.kohakutr", "two", 100).close()
    else:
        _copy_without_log(first, second)
        with closing(SessionStore(second / "s.kohakutr")) as elsewhere:
            _say(elsewhere, 100)
    before = (second / "s.kohakutr").read_bytes()
    place.lead_to(second)
    _say(store, 2)
    store.flush_or_hold()
    assert store.unsaved_since is not None
    store.close()
    assert (second / "s.kohakutr").read_bytes() == before
    [kept] = kept_aside()
    assert Path(kept.session) == place.path

    # Its own file comes back, and has all of it at its next opening.
    place.lead_to(first)
    assert _said(place.path)[0] == [0, 1, 2]
    assert not kept_aside()


@pytest.mark.skipif(os.name == "nt", reason="an open file cannot be deleted")
@pytest.mark.parametrize("said_since", [True, False])
@pytest.mark.parametrize("back", ["the file", "a copy of what was kept"])
def test_a_file_that_is_gone_at_the_end_is_kept_whole(tmp_path, said_since, back):
    """Somebody deleted it, but who has it open can still read it."""
    place = _Place(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    place.lead_to(folder)
    store = _session(place.path, "one", 0, 1)
    store.state["p:n"] = 1
    store.flush()
    place.lead_to(None)
    if said_since:
        _say(store, 2)
        store.flush_or_hold()
    store.close(update_status=False)
    [kept] = kept_aside()
    assert kept.whole and Path(kept.session) == place.path

    bring_back_kept()
    assert kept_aside() == [kept]
    if back == "the file":
        place.lead_to(folder)
    else:
        (tmp_path / "second").mkdir()
        shutil.copy(kept.file, tmp_path / "second" / "s.kohakutr")
        place.lead_to(tmp_path / "second")
    assert _said(place.path) == ([0, 1, 2] if said_since else [0, 1], 1)
    assert not kept_aside()


def test_of_a_file_that_nobody_can_read_only_the_last_is_kept(tmp_path):
    place = _Place(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    place.lead_to(folder)
    store = _session(place.path, "one", 0, 1)
    store.checkpoint()
    with errors_as_text():
        kill_open_files(folder)
        place.lead_to(None)
        _say(store, 2)
        store.flush_or_hold()
        store.close()
    [kept] = kept_aside()
    assert not kept.whole
    place.lead_to(folder)
    assert _said(place.path)[0] == [0, 1, 2]
    assert not kept_aside()


def test_what_a_dead_file_may_have_had_is_not_taken_for_saved(tmp_path):
    """An older copy, and nothing in this process knows any more what it lacks."""
    place = _Place(tmp_path)
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    place.lead_to(first)
    _session(place.path, "one", 0, 1).close()
    _copy(first, second)
    with closing(SessionStore(place.path)) as store:
        _say(store, 2)
    store = SessionStore(place.path)
    with errors_as_text():
        kill_open_files(first)
        place.lead_to(second)
        _say(store, 3)
        store.flush_or_hold()
        assert store.unsaved_since is not None
        store.close()
    assert [Path(kept.session) for kept in kept_aside()] == [place.path]
