"""Where sessions are saved, and what is shown of one."""

from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
    sidecar_path_for,
)
from kohakuterrarium.studio.persistence.store import (
    default_session_dir,
    session_history_payload,
)
from kohakuterrarium.utils.config_dir import config_dir


@pytest.mark.parametrize("named", [False, True])
def test_the_folder_is_the_named_one_or_that_of_kt_now(monkeypatch, tmp_path, named):
    """The address of a folder means that folder, not one called ``file:`` here."""
    monkeypatch.chdir(tmp_path)
    folder = config_dir() / "sessions"
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    if named:
        folder = tmp_path.resolve() / "saved here"
        monkeypatch.setenv("KT_SESSION_DIR", folder.as_uri())
    folder.mkdir(parents=True, exist_ok=True)
    assert default_session_dir() == folder
    try:
        assert get_session_index_default().path == str(sidecar_path_for(folder))
    finally:
        close_session_index()
    assert not (tmp_path / "file:").exists()


@pytest.mark.parametrize("running", [False, True])
def test_a_job_without_an_end_was_interrupted_unless_it_runs(tmp_path, running):
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("sess", "agent", "/p", "/w", ["alice"])
        store.append_event("alice", "subagent_call", {"name": "look", "job_id": "j1"})
        # What only the model was told is not part of a message.
        slips = {"slips": [[0, "for the model"]], "turn_index": 1}
        said = {"role": "user", "content": "typed"}
        store.save_conversation("alice", [{**said, "metadata": slips}])
        live = {"live_job_ids": {"j1"}} if running else {}
        shown = session_history_payload(store, "alice", **live)
    ends = [e["job_id"] for e in shown["events"] if e["type"] == "subagent_result"]
    assert ends == ([] if running else ["j1"])
    assert shown["messages"] == [{**said, "metadata": {"turn_index": 1}}]
