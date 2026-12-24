"""Artifacts that follow a session into its new file."""

import shutil
from contextlib import closing

import pytest

from kohakuterrarium.session import building as module
from kohakuterrarium.session.building import copy_artifacts
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import INCOMING_FOLDER


@pytest.fixture
def files(tmp_path):
    origin = tmp_path / "s.artifacts"
    (origin / "sub").mkdir(parents=True)
    (origin / "sub" / "nested.txt").write_text("nested")
    (origin / "sub" / "old.txt").write_text("from the source")
    (origin / "top.txt").write_text("top")
    return tmp_path


def _copy(folder, source="s.kohakutr", target="s.kohakutr-v4"):
    building = folder / ".copy.migrating.artifacts"
    copy_artifacts(folder / source, folder / target, building)
    assert not building.exists()
    return folder / "s.kohakutr.artifacts"


def test_every_file_is_copied_and_the_source_stays(files):
    into = _copy(files)
    assert (into / "sub" / "nested.txt").read_text() == "nested"
    assert (into / "top.txt").read_text() == "top"
    assert (files / "s.artifacts" / "top.txt").read_text() == "top"


def test_a_file_the_target_already_has_is_kept(files):
    into = files / "s.kohakutr.artifacts"
    (into / "sub").mkdir(parents=True)
    (into / "sub" / "old.txt").write_text("from the target")
    _copy(files)
    assert (into / "sub" / "old.txt").read_text() == "from the target"
    assert (into / "sub" / "nested.txt").read_text() == "nested"


def test_versions_with_one_directory_and_sessions_without_need_nothing(files):
    into = _copy(files, "other.kohakutr")
    assert not into.exists()
    into.mkdir()
    (into / "a.txt").write_text("a")
    _copy(files, "s.kohakutr.v3")
    assert [path.name for path in into.iterdir()] == ["a.txt"]


def test_files_that_have_not_arrived_yet_are_left_out_of_a_fork(files):
    (files / "s.artifacts" / INCOMING_FOLDER).mkdir()
    (files / "s.artifacts" / INCOMING_FOLDER / "half.png").write_text("half")
    with closing(SessionStore(files / "s.kohakutr")) as source:
        event_id = source.append_event("a", "user_message", {"content": "hi"})[1]
        source.fork(str(files / "child.kohakutr"), at_event_id=event_id).close()
    into = files / "child.artifacts"
    names = {path.relative_to(into).as_posix() for path in into.rglob("*")}
    assert names == {"sub", "sub/nested.txt", "sub/old.txt", "top.txt"}


def test_a_failed_copy_leaves_no_files_behind(files, monkeypatch):
    def half(origin, building, **_):
        building.mkdir()
        shutil.copy2(origin / "top.txt", building)
        raise OSError("disk full")

    monkeypatch.setattr(module.shutil, "copytree", half)
    with pytest.raises(OSError, match="disk full"):
        _copy(files)
    assert not (files / "s.kohakutr.artifacts").exists()
    assert not (files / ".copy.migrating.artifacts").exists()
