"""Unit tests for ``studio/node/sessions/known.py``: the host's side."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.node.sessions.known import about, keep_facts
from kohakuterrarium.studio.sessions.live import tracking
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory

RUBY = {"kind": "gem", "id": "ruby"}


@pytest.fixture
def directory(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(tracking, "_kept", {})
    return OwnDirectory()


def test_the_host_knows_whose_files_are_kept_there(directory, tmp_path):
    service = SimpleNamespace(directory=directory)
    keep_facts(service)
    # Another node of this server keeps one too.
    other, mine = tmp_path / "other.kohakutr", tmp_path / "mine.kohakutr"
    tracking.keep(str(other), RUBY)
    kept = {str(mine): RUBY}

    directory.take({"full": True, "graphs": {}, "stirs": 0, "about": {"kept": kept}})
    assert about() == {"kept": {str(other): RUBY, str(mine): RUBY}}
    assert tracking.kept_by(mine, {"kind": "gem"}) == RUBY
    directory.take({"full": False, "graphs": {}, "stirs": 0, "about": {"kept": {}}})
    assert about() == {"kept": {str(other): RUBY}}


def test_what_a_session_here_was_told_does_not_touch_that_of_a_worker(directory):
    service = SimpleNamespace(directory=directory)
    keep_facts(service)
    meta_for(service)["far"] = {"on_node": "w1"}
    meta_for(service)["near"] = {"name": "Walk"}
    gone = {
        "full": False,
        "graphs": {"near": None, "far": None},
        "about": {},
        "stirs": 0,
    }
    directory.take(gone)
    assert meta_for(service) == {"far": {"on_node": "w1"}}
