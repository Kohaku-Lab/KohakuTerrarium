"""v2 to v3 migration against real session files."""

import pytest

from kohakuterrarium.session.migrations import MIGRATORS, ensure_latest_version
from kohakuterrarium.session.migrations import v2_to_v3
from kohakuterrarium.session.store import SessionStore

AGENT = "alice"


def _build_v2(path, turns=40):
    store = SessionStore(path)
    store.init_meta("sess", "agent", "/p", "/w", [AGENT])
    store.meta["format_version"] = 2
    lineage = []
    for turn in range(1, turns + 1):
        for kind in ("user_message", "text_chunk", "token_usage"):
            store.append_event(
                AGENT,
                kind,
                {"content": f"turn {turn} searchable words"},
                turn_index=turn,
                branch_id=1,
                parent_branch_path=list(lineage),
            )
        lineage.append((turn, 1))
    store.append_event(
        AGENT,
        "user_message",
        {"content": "a second branch"},
        turn_index=3,
        branch_id=2,
        parent_branch_path=lineage[:2],
    )
    store.save_channel_message("ops", {"sender": AGENT, "content": "channel note"})
    store.save_job("job-1", {"status": "completed"})
    store.state["custom:key"] = {"kept": True}
    store.flush()
    snapshot = _contents(store)
    assert all(
        "pbn" not in row and "parent_branch_path" in row
        for row in store.events.raw.values()
    )
    store.close(update_status=False)
    return snapshot


def _contents(store):
    return {
        "events": store.get_events(AGENT),
        "keys": [key.decode() for key in store.events.keys()],
        "channel": store.get_channel_messages("ops"),
        "job": store.load_job("job-1"),
        "state": store.state.get("custom:key"),
        "search": sorted(hit["meta"]["event_id"] for hit in store.search("turn 7")),
        "max_id": store.global_max_event_id,
    }


def test_migrated_file_reads_the_same_and_stores_nodes(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr.v3"
    before = _build_v2(source, turns=300)
    source_bytes = source.read_bytes()

    v2_to_v3.migrate(str(source), str(target))

    assert source.read_bytes() == source_bytes
    # The freed space is returned, not left as empty pages.
    assert target.stat().st_size < source.stat().st_size * 0.8
    store = SessionStore(target)
    try:
        assert _contents(store) == before
        assert before["search"], "the search must have something to find"
        meta = store.load_meta()
        assert meta["format_version"] == 3
        assert meta["migrated_from"]["source_version"] == 2
        assert meta["migrated_from"]["migrated_from"] == str(source)
        assert meta["lineage"]["migration"]["migrator"] == "v2_to_v3"
        raw = list(store.events.raw.values())
        assert all("parent_branch_path" not in row for row in raw)
        assert all("pbn" in row for row in raw)
        # One node per distinct lineage step; the sibling branch adds none.
        assert len(store.event_paths) == 299
        # A migrated store keeps writing nodes.
        store.append_event(
            AGENT, "text", {}, turn_index=2, branch_id=1, parent_branch_path=[(1, 1)]
        )
        store.flush()
        assert "pbn" in store.events.raw[f"{AGENT}:e{len(raw):06d}"]
    finally:
        store.close(update_status=False)


def test_refuses_a_missing_source_and_an_existing_target(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr.v3"
    with pytest.raises(FileNotFoundError):
        v2_to_v3.migrate(str(source), str(target))
    _build_v2(source, turns=2)
    target.write_bytes(b"taken")
    with pytest.raises(FileExistsError):
        v2_to_v3.migrate(str(source), str(target))
    assert target.read_bytes() == b"taken"


def test_resume_path_migrates_and_a_failed_rewrite_leaves_no_target(
    tmp_path, monkeypatch
):
    assert MIGRATORS[(2, 3)] is v2_to_v3.migrate
    source = tmp_path / "s.kohakutr.v2"
    before = _build_v2(source, turns=3)

    def broken(target, lineage):
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(v2_to_v3, "_rewrite_events", broken)
        with pytest.raises(RuntimeError, match="v2→v3 failed"):
            ensure_latest_version(source)
    assert not (tmp_path / "s.kohakutr.v3").exists()

    migrated = ensure_latest_version(source)
    assert migrated == tmp_path / "s.kohakutr.v3"
    store = SessionStore(migrated, read_only=True)
    try:
        assert store.get_events(AGENT) == before["events"]
    finally:
        store.close()
    # The migrated file is the newest one from either name.
    assert ensure_latest_version(source) == migrated
    assert ensure_latest_version(migrated) == migrated


def test_a_live_source_is_copied_with_its_buffered_events(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    _build_v2(source, turns=2)
    live = SessionStore(source)
    live._flush._every_n = 0
    live._flush._every_seconds = 0
    try:
        live.append_event(AGENT, "text", {"content": "still buffered"})
        v2_to_v3.migrate(str(source), str(tmp_path / "s.kohakutr.v3"))
        expected = live.get_events(AGENT)
    finally:
        live.close(update_status=False)
    store = SessionStore(tmp_path / "s.kohakutr.v3", read_only=True)
    try:
        assert store.get_events(AGENT) == expected
        assert expected[-1]["content"] == "still buffered"
    finally:
        store.close()
