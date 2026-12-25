"""What a plugin is told of sessions it remembers: one that is gone is never quoted."""

import pytest

from kohakuterrarium.session.given import GIVEN_KEY, given_by
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deleted import DELETED_FILE
from kohakuterrarium.studio.persistence.deletion import delete_saved
from kohakuterrarium.studio.persistence.known import known_sessions
from kohakuterrarium.studio.persistence.projects.marks import mark_sessions
from kohakuterrarium.studio.persistence.store import delete_session_files

SAVED = {"state": "saved", "hidden": False, "given_by": ""}
HIDDEN = SAVED | {"hidden": True}
DELETED = SAVED | {"state": "deleted"}


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "sessions"
    folder.mkdir()
    return folder


def _save(folder, name, session_id="", **meta):
    store = SessionStore(folder / f"{name}.kohakutr")
    try:
        store.init_meta(session_id or name, "agent", "/p", "/w", ["bay"])
        for key, value in meta.items():
            store.meta[key] = value
        store.append_event("bay", "user_input", {"content": "hello"})
    finally:
        store.close()


def _known(folder, *ids):
    return known_sessions([folder], ids)


def test_a_session_is_saved_then_hidden_then_deleted_and_may_come_back(folder):
    _save(folder, "pier", "graph_1")
    ids = ("pier", "graph_1")
    assert _known(folder, *ids, "never") == dict.fromkeys(ids, SAVED)

    mark_sessions(["pier"], {"hidden": True})
    assert _known(folder, *ids) == dict.fromkeys(ids, HIDDEN)

    delete_saved("pier", folder)
    assert _known(folder, *ids, "never") == dict.fromkeys(ids, DELETED)
    said = (folder / DELETED_FILE).read_text()
    assert "pier" not in said and "graph_1" not in said

    # Such as from a backup.
    _save(folder, "pier", "graph_1")
    assert _known(folder, "graph_1")["graph_1"]["state"] == "saved"


def test_files_that_go_without_the_user_are_no_deletion(folder):
    _save(folder, "tidied")
    _save(folder, "by_hand")
    delete_session_files("tidied", folder)
    (folder / "by_hand.kohakutr").unlink()
    assert _known(folder, "tidied", "by_hand") == {}


def test_a_fork_does_not_keep_its_original_and_loses_nothing_with_it(folder):
    fork = {"fork": {"parent_session_id": "first", "parent_path": "first.kohakutr"}}
    _save(folder, "first")
    _save(folder, "branch", lineage=fork)
    delete_saved("first", folder)
    assert _known(folder, "first", "branch") == {"first": DELETED, "branch": SAVED}
    _save(folder, "first")
    delete_saved("branch", folder)
    assert _known(folder, "first", "branch") == {"first": SAVED, "branch": DELETED}


def test_a_divided_session_is_there_until_its_last_half_is_gone(folder):
    for name in ("left", "right"):
        _save(folder, name, parent_session_ids=["whole"])
    mark_sessions(["left"], {"hidden": True})
    assert _known(folder, "whole") == {"whole": SAVED}
    delete_saved("right", folder)
    assert _known(folder, "whole") == {"whole": HIDDEN}
    delete_saved("left", folder)
    assert _known(folder, "whole") == {"whole": DELETED}


def test_a_copy_names_who_gave_it(folder):
    _save(folder, "gift", **{GIVEN_KEY: given_by("Mei", "session")})
    assert _known(folder, "gift") == {"gift": SAVED | {"given_by": "Mei"}}
