"""Unit tests for :mod:`kohakuterrarium.terrarium.session.record_copy`."""

import pytest

from kohakuterrarium.modules.plugin.base import plugin_state_prefix
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.event_copy import copy_events_into
from kohakuterrarium.terrarium.session.record_copy import copy_records


@pytest.fixture
def stores(tmp_path):
    opened = [SessionStore(tmp_path / f"{n}.kohakutr") for n in ("src", "dst")]
    yield opened
    for store in opened:
        store.close(update_status=False)


def _copy(src, dst, live=(), *, duplicate=False):
    ids = {}
    copy_events_into(src, dst, ids)
    copy_records(src, dst, live, ids, duplicate=duplicate)
    return ids


class TestAgentState:
    def test_live_agent_replaces_and_other_agents_fill_gaps(self, stores):
        src, dst = stores
        for name in ("alice", "bob", "carol"):
            src.append_event(name, "user_message", {"content": "from src"})
            src.state[f"{name}:scratchpad"] = {"at": "src"}
            src.save_conversation(name, [{"role": "user", "content": "src"}])
        for name in ("alice", "bob"):
            dst.append_event(name, "user_message", {"content": "from src"})
            dst.state[f"{name}:scratchpad"] = {"at": "dst"}
            dst.state[f"{name}:turn_count"] = 9
            dst.save_conversation(name, [{"role": "user", "content": "dst"}])

        _copy(src, dst, ["alice"])

        pads = {n: dst.load_scratchpad(n)["at"] for n in ("alice", "bob", "carol")}
        assert pads == {"alice": "src", "bob": "dst", "carol": "src"}
        # A key only the stale copy had is gone for the live agent alone.
        assert dst.load_turn_count("alice") == 0
        assert dst.load_turn_count("bob") == 9
        said = {n: dst.load_conversation(n)[0]["content"] for n in pads}
        assert said == {"alice": "src", "bob": "dst", "carol": "src"}

    def test_plugin_state_of_a_departed_creature_fills_gaps(self, stores):
        src, dst = stores
        key = plugin_state_prefix("carol") + '"todo","open"]'
        src.append_event("carol", "user_message", {"content": "hi"})
        src.state[key] = 3
        _copy(src, dst, ["alice"])
        assert dst.state[key] == 3
        src.state[key] = 4
        _copy(src, dst, ["alice"])
        assert dst.state[key] == 3

    def test_agent_name_that_extends_another_keeps_its_own_state(self, stores):
        src, dst = stores
        src.save_conversation("team", [{"role": "user", "content": "a"}])
        src.save_conversation("team:lead", [{"role": "user", "content": "b"}])
        src.state["team:lead:turn_count"] = 4
        dst.save_conversation("team:lead", [{"role": "user", "content": "c"}])
        dst.state["team:lead:turn_count"] = 7
        _copy(src, dst, ["team"])
        assert dst.load_turn_count("team:lead") == 7

    def test_file_bookkeeping_and_flushed_text_stay_behind(self, stores):
        src, dst = stores
        src.append_event("alice", "user_message", {"content": "hi"})
        src.state["alice:open_text"] = "already an event"
        src.state["resume:clean_checkpoint"] = {"alice": 1}
        src.state["embedding_config"] = {"provider": "model2vec"}
        src.state["plugin:legacy:key"] = 1
        _copy(src, dst, ["alice"])
        assert dst.state.get("alice:open_text") is None
        assert dst.state.get("resume:clean_checkpoint") is None
        assert dst.state["embedding_config"] == {"provider": "model2vec"}
        # State no agent owns belongs to the whole session, not to a merge.
        assert dst.state.get("plugin:legacy:key") is None
        _copy(src, dst, ["alice"], duplicate=True)
        assert dst.state["plugin:legacy:key"] == 1


class TestChannels:
    def test_messages_are_appended_once_and_searchable(self, stores):
        src, dst = stores
        shared = {"sender": "a", "content": "shared history", "message_id": "m1"}
        for store in stores:
            store.save_channel_message("ops", dict(shared, ts=1))
        dst.save_channel_message(
            "ops", {"sender": "b", "content": "only in destination", "ts": 2}
        )
        src.save_channel_message(
            "ops", {"sender": "a", "content": "zebra from the source", "ts": 3}
        )
        for _ in range(2):
            _copy(src, dst)
            assert [m["content"] for m in dst.get_channel_messages("ops")] == [
                "shared history",
                "only in destination",
                "zebra from the source",
            ]
        [hit] = dst.search("zebra")
        assert hit["meta"]["channel"] == "ops"
        assert dst.channels[hit["meta"]["channel_key"]]["sender"] == "a"
        # The next message takes a new row.
        dst.save_channel_message("ops", {"sender": "b", "content": "later", "ts": 4})
        assert len(dst.get_channel_messages("ops")) == 4

    def test_rename_index_moves_with_the_messages(self, stores):
        src, dst = stores
        for n in range(2):
            dst.save_channel_message("old", {"sender": "b", "content": f"d{n}"})
        for n in range(3):
            src.save_channel_message("old", {"sender": "a", "content": f"s{n}"})
        src.meta["channel_renames"] = [{"old": "old", "new": "new", "upto": 2}]
        _copy(src, dst)
        [record] = dst.meta["channel_renames"]
        physical = {
            dst.channels[key]["content"]: int(str(key, "utf-8").rpartition(":m")[2])
            for key in dst.channels.keys(prefix="old:m")
        }
        assert physical["s1"] < record["upto"] <= physical["s2"]
        _copy(src, dst)
        assert dst.meta["channel_renames"] == [record]


class TestSubagentRuns:
    def test_live_parent_keeps_its_run_numbers(self, stores):
        src, dst = stores
        for store, job in ((dst, "job-dst"), (src, "job-src")):
            run = store.next_subagent_run("alice", "explore")
            store.save_subagent(
                "alice", "explore", run, {"job_id": job}, [{"role": "user"}]
            )
        _copy(src, dst, ["alice"])
        _copy(src, dst, ["alice"])
        jobs = {row["run"]: row["meta"]["job_id"] for row in dst.list_subagent_runs()}
        assert jobs == {0: "job-src", 1: "job-dst"}
        assert dst.load_subagent_conversation("alice", "explore", 1)
        assert dst.next_subagent_run("alice", "explore") == 2

    def test_reserved_run_is_not_handed_out_twice(self, stores):
        src, dst = stores
        running = src.next_subagent_run("alice", "explore")
        _copy(src, dst, ["alice"])
        assert dst.next_subagent_run("alice", "explore") == running + 1


class TestJobsRollupsArtifacts:
    def test_later_job_record_and_live_rollup_win(self, stores):
        src, dst = stores
        src.save_job("j1", {"state": "done"})
        dst.jobs["j1"] = {"state": "running", "ts": 1.0}
        dst.save_job("j2", {"state": "done"})
        src.jobs["j2"] = {"state": "running", "ts": 1.0}
        for name in ("alice", "bob"):
            src.save_turn_rollup(name, 1, {"tokens": 5})
            dst.save_turn_rollup(name, 1, {"tokens": 3})
        _copy(src, dst, ["alice"])
        assert (dst.load_job("j1")["state"], dst.load_job("j2")["state"]) == (
            "done",
            "done",
        )
        assert dst.get_turn_rollup("alice", 1)["tokens"] == 5
        assert dst.get_turn_rollup("bob", 1)["tokens"] == 3

    def test_artifact_files_follow(self, stores):
        src, dst = stores
        src.write_artifact("shots/one.png", b"pixels")
        src.write_artifact("shots/both.png", b"from src")
        # The destination already has this folder and one of its files.
        dst.write_artifact("shots/both.png", b"from dst")
        _copy(src, dst, ["alice"])
        assert (dst.artifacts_dir / "shots" / "both.png").read_bytes() == b"from dst"
        assert (dst.artifacts_dir / "shots" / "one.png").read_bytes() == b"pixels"

    def test_one_failing_part_does_not_stop_the_others(self, stores, monkeypatch):
        src, dst = stores
        src.save_job("j1", {"state": "done"})

        def refuse(*_args, **_kwargs):
            raise OSError("disk")

        monkeypatch.setattr(dst, "append_channel_messages", refuse)
        src.save_channel_message("ops", {"sender": "a", "content": "x"})
        _copy(src, dst)
        assert dst.load_job("j1")["state"] == "done"
