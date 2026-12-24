"""Unit tests for :mod:`kohakuterrarium.studio.persistence.artifact_use`."""

from pathlib import Path

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.persistence.session_index.current import current_index
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.terrarium.session.coord import (
    merge_session_stores,
    split_session_store,
)

PICTURE = "generated_images/cat.png"


def _save(folder: Path, name: str, **meta) -> Path:
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}.kohakutr"
    store = SessionStore(str(path))
    store.init_meta(name, "agent", "/p", "/w", ["alice"])
    for key, value in meta.items():
        store.meta[key] = value
    store.append_event("alice", "user_input", {"content": "hello"})
    store.write_artifact(PICTURE, b"cat")
    store.close()
    return path


def _copy(source: Path, target: Path, how: str) -> None:
    """Make ``target`` out of ``source`` as the engine does."""
    target.parent.mkdir(exist_ok=True)
    store = SessionStore(str(source))
    if how == "fork":
        made = [store.fork(str(target), at_event_id=1, name=target.stem)]
    elif how == "split":
        made = split_session_store(store, [target])
    else:
        made = [merge_session_stores([store], target)]
    for one in (*made, store):
        one.close()


def _has_picture(session: Path) -> bool:
    return (artifacts_folder(session) / PICTURE).is_file()


def _delete(session: Path, *, looked: bool = True) -> None:
    """Delete it with its files; ``looked``: the session list has read all of them."""
    root = _root(session)
    if looked:
        current_index(root)
    assert delete_session_files(session.stem, root, artifacts=True)
    assert not session.exists()


def _root(session: Path) -> Path:
    folder = session.parent
    return folder.parent if folder.name == "mirror" else folder


def test_without_being_asked_for_they_stay(tmp_path):
    alone = _save(tmp_path, "alone")
    assert delete_session_files("alone", tmp_path) == [alone]
    assert _has_picture(alone)


def test_the_artifacts_of_a_session_on_its_own_go(tmp_path):
    alone, other = _save(tmp_path, "alone"), _save(tmp_path, "other")
    _copy(other, tmp_path / "fork.kohakutr", "fork")
    _delete(alone)
    assert not artifacts_folder(alone).exists()
    assert _has_picture(other)


@pytest.mark.parametrize("how", ["fork", "split", "merge"])
@pytest.mark.parametrize("place", ["copy", "mirror/copy"])
def test_they_stay_while_a_session_made_from_it_is_there(tmp_path, how, place):
    source, copy = _save(tmp_path, "source"), tmp_path / f"{place}.kohakutr"
    _copy(source, copy, how)
    _delete(source)
    assert _has_picture(source) and _has_picture(copy)
    # Nobody is left who could show those of the copy.
    _delete(copy)
    assert not artifacts_folder(copy).exists()


@pytest.mark.parametrize("how", ["fork", "split", "merge"])
def test_a_deleted_session_in_between_hides_no_relation(tmp_path, how):
    source, between = _save(tmp_path, "source"), tmp_path / "between.kohakutr"
    _copy(source, between, "fork")
    _copy(between, tmp_path / "last.kohakutr", how)
    _delete(between)
    _delete(source)
    assert _has_picture(source) and _has_picture(between)


def test_a_fork_that_the_session_list_has_not_seen_counts(tmp_path):
    """What the index knows of the others is from before the session went on in one."""
    source, other = _save(tmp_path, "source"), _save(tmp_path, "other")
    current_index(tmp_path)
    store = SessionStore(str(other))
    store.meta["parent_session_ids"] = ["source"]
    store.close()
    _delete(source, looked=False)
    assert _has_picture(source)


def test_a_fork_in_another_folder_counts(tmp_path):
    source = _save(tmp_path / "here", "source")
    _copy(source, tmp_path / "there" / "fork.kohakutr", "fork")
    _delete(source)
    assert _has_picture(source)


def test_sessions_of_one_team_count(tmp_path):
    team = [{"sid": "one", "on_node": "w1"}, {"sid": "two", "on_node": "w2"}]
    one = _save(tmp_path / "mirror", "one", cluster_members=team)
    two = _save(tmp_path / "mirror", "two", cluster_members=team)
    _delete(one)
    assert _has_picture(one) and _has_picture(two)


def test_they_stay_when_a_session_cannot_be_read(tmp_path):
    source = _save(tmp_path, "source")
    (tmp_path / "broken.kohakutr").write_bytes(b"no session")
    _delete(source)
    assert _has_picture(source)
