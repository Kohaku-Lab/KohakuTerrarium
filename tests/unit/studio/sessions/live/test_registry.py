"""The list of the sessions that KT has to bring back."""

import os
import time
from types import SimpleNamespace

from kohakuterrarium.session.vault.pages import PAGE_SIZE, page_size
from kohakuterrarium.studio.sessions.live import registry as reg


def test_rows_are_added_updated_and_removed_by_resolved_path(tmp_path, monkeypatch):
    live = reg.LiveSessions(tmp_path / "runtime" / "live.kvault")
    target = tmp_path / "s" / "a.kohakutr"
    row = live.add(
        target, session_id="g1", session_dir=str(tmp_path / "s"), boot_id="b1"
    )
    assert row["path"] == str(target.resolve())
    assert (row["session_id"], row["boot_id"], row["claimed_by"], row["failed"]) == (
        "g1",
        "b1",
        None,
        None,
    )
    same = tmp_path / "s" / ".." / "s" / "a.kohakutr"
    assert live.get(same) == row
    ignores_case = os.path.normcase("A") == "a"
    assert (live.get(str(target).upper()) == row) is ignores_case
    updated = live.update(same, failed="boom", claimed_by="b2")
    assert (updated["failed"], updated["claimed_by"]) == ("boom", "b2")
    readded = live.add(target, session_id="g2", session_dir="d", boot_id="b3")
    assert readded["added_at"] == row["added_at"]
    assert readded["failed"] is None and readded["session_id"] == "g2"
    assert readded["claimed_by"] == "b2"
    assert live.update(tmp_path / "missing", failed="x") is None
    # Windows tells the same time for up to 15 ms.
    monkeypatch.setattr(
        reg, "time", SimpleNamespace(time=lambda: 2e9, monotonic=time.monotonic)
    )
    for name in ("c", "b"):
        path = tmp_path / f"{name}.kohakutr"
        live.add(path, session_id=name, session_dir="", boot_id="b")
    monkeypatch.undo()
    live.close()
    live = reg.LiveSessions(tmp_path / "runtime" / "live.kvault")
    assert [one["session_id"] for one in live.rows()] == ["g2", "c", "b"]
    assert live.remove(same) is True
    assert live.remove(target) is False
    assert [one["session_id"] for one in live.rows()] == ["c", "b"]
    live.close()


def test_a_list_with_large_pages_keeps_its_rows(tmp_path, monkeypatch):
    file = tmp_path / "live.kvault"
    with monkeypatch.context() as earlier:
        earlier.setattr(reg, "PAGE_SIZE", 32768)
        live = reg.LiveSessions(file)
        row = live.add(tmp_path / "a", session_id="a", session_dir="d", boot_id="b")
        live.close()
    assert page_size(file) == 32768
    live = reg.LiveSessions(file)
    assert page_size(file) == PAGE_SIZE and live.rows() == [row]
    live.close()
