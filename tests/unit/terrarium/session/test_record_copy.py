"""Unit tests for :mod:`kohakuterrarium.terrarium.session.record_copy`."""

from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle import tables
from kohakuterrarium.session.store.lifecycle.table_policy import (
    DEFAULT_TABLE_POLICY,
    TablePolicy,
)
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.session.store.records.plugin_state import plugin_state_prefix
from kohakuterrarium.terrarium.session.record_copy import RecordCopy
from tests.helpers.sessions.event_copy import copy_events_into
from tests.helpers.sessions.session_formats import store_whole


@pytest.fixture
def stores(tmp_path):
    opened = [SessionStore(tmp_path / f"{n}.kohakutr") for n in ("src", "dst")]
    yield opened
    for store in opened:
        store.close(update_status=False)


def _copy(src, dst, live=(), *, duplicate=False, renames=None):
    ids = {}
    copy_events_into(src, dst, ids, renames)
    copy = RecordCopy(src, dst, renames)
    for _ in copy.warm():
        pass
    copy.finish(live, ids, duplicate=duplicate)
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

    def test_a_checkpoint_the_copy_replaced_is_saved_again(self, stores):
        src, dst = stores
        branch = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}

        def save(store, text):
            store.save_branch_snapshot(
                "a",
                [{"role": "user", "content": text}],
                branch=branch,
                watermark=0,
                compact_state={"compact_count": 0, "last_compact_time": 0.0},
                sequence=store.content_sequence("a"),
            )
            return store.load_conversation("a")

        own = save(dst, "own")
        theirs = save(src, "theirs")
        _copy(src, dst, ["a"])
        assert dst.load_conversation("a") == theirs
        assert save(dst, "own") == own
        assert dst.load_branch_snapshot("a", {1: 1})["messages"] == own

    @pytest.mark.parametrize("whole", ["src", "dst"])
    def test_conversations_change_to_the_form_of_the_file(self, tmp_path, whole):
        paths = {n: tmp_path / f"{n}.kohakutr" for n in ("src", "dst")}
        for path in paths.values():
            with closing(SessionStore(path)) as store:
                store.meta["format_version"] = FORMAT_VERSION
        store_whole(paths[whole])
        with (
            closing(SessionStore(paths["src"])) as src,
            closing(SessionStore(paths["dst"])) as dst,
        ):
            said = {}
            for branch in (1, 2):
                src.append_event("a", "text", {"content": "x"})
                said[branch] = [{"role": "user", "content": f"branch {branch}"}] * 40
                src.save_branch_snapshot(
                    "a",
                    said[branch],
                    branch={
                        "turn_index": 1,
                        "branch_id": branch,
                        "parent_branch_path": [],
                    },
                    watermark=src.max_event_id("a"),
                )
            dst.append_event("other", "text", {"content": "takes the first ids"})
            _copy(src, dst, ["a"])
            assert (dst.conversation.segments is None) == (whole == "dst")
            assert (src.conversation.segments is None) == (whole == "src")
            copied, original = load_records(dst, "a"), load_records(src, "a")
            assert [r["messages"] for r in copied] == [said[1], said[2]]
            assert [r["watermark"] for r in original] == [1, 2]
            assert [r["watermark"] for r in copied] == [
                event["event_id"] for event in dst.get_events("a")
            ]
            assert dst.load_conversation("a") == said[2]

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
        src.state["alice:open_text"] = {"pieces": 1, "tail": "already"}
        src.state["alice:open_text:0"] = "an event"
        src.state["resume:clean_checkpoint"] = {"alice": 1}
        # The former index itself lies in tables that are not copied.
        src.state["vec_dimensions"] = 64
        src.state["alice:indexed_events"] = 1
        src.state["embedding_config"] = {"provider": "model2vec"}
        src.state["plugin:legacy:key"] = 1
        _copy(src, dst, ["alice"])
        assert dst.state.get("alice:open_text") is None
        assert dst.state.get("alice:open_text:0") is None
        assert dst.state.get("resume:clean_checkpoint") is None
        assert dst.state.get("vec_dimensions") is None
        assert dst.state.get("alice:indexed_events") is None
        assert dst.state["embedding_config"] == {"provider": "model2vec"}
        # Another creature's plugin would fall back to it.
        assert dst.state.get("plugin:legacy:key") is None
        _copy(src, dst, ["alice"], duplicate=True)
        assert dst.state["plugin:legacy:key"] == 1


class TestAnyRecord:
    """Records this module has no rule for come along by the shape of their key."""

    @pytest.fixture
    def stores(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tables, "TABLE_NAMES", (*tables.TABLE_NAMES, "shells"))
        monkeypatch.setitem(DEFAULT_TABLE_POLICY, "shells", TablePolicy())
        opened = [SessionStore(tmp_path / f"{n}.kohakutr") for n in ("src", "dst")]
        yield opened
        for store in opened:
            store.close(update_status=False)

    def test_new_state_tables_and_files_follow(self, stores):
        src, dst = stores
        for store, value in ((src, "src"), (dst, "dst")):
            store.append_event("alice", "user_message", {"content": value})
            for table in (store.state, store.shells):
                table["shell:alice:v1"] = {"agent": "alice", "at": value}
                table["shell:shared"] = {"at": value}
                table[f"shell:only-{value}"] = {"at": value}
        src.write_artifact("shells/s1/v1.html", b"one")

        _copy(src, dst, ["alice"], renames={"alice": "alice_2"})

        for table in (dst.state, dst.shells):
            assert table["shell:alice:v1"]["at"] == "dst"
            assert table["shell:alice_2:v1"]["at"] == "src"
            assert table["shell:shared"]["at"] == "dst"
            assert table["shell:only-src"]["at"] == "src"
            assert table["shell:only-dst"]["at"] == "dst"
        assert dst.shells["shell:alice_2:v1"]["agent"] == "alice_2"
        assert (dst.artifacts_dir / "shells/s1/v1.html").read_bytes() == b"one"
        # A departed creature's new rows come too, and none in dst are lost.
        for store in (src, dst):
            store.append_event("bob", "note", {"n": 1})
            store.state["bob:scratchpad"] = {}
        for table in (src.state, src.shells):
            table["shell:bob:v2"] = {"at": "src"}
        _copy(src, dst, ["alice"])
        for table in (dst.state, dst.shells):
            assert table["shell:bob:v2"]["at"] == "src"
            assert table["shell:alice_2:v1"]["at"] == "src"
        dst.state["shell:alice:dst-only"] = 1
        _copy(src, dst, ["alice"])
        assert dst.state["shell:alice:dst-only"] == 1
        # Without a rename the live creature's rows replace the older copy.
        src.shells["shell:alice:v1"] = {"agent": "alice", "at": "newer"}
        _copy(src, dst, ["alice"])
        assert dst.shells["shell:alice:v1"]["at"] == "newer"

    def test_rows_changed_while_the_copy_runs_arrive_as_they_are_last(self, stores):
        src, dst = stores
        src.append_event("alice", "note", {"n": 1})
        src.shells["shell:shared"] = {"at": "early"}
        src.shells["shell:alice:v1"] = {"at": "early"}
        copy = RecordCopy(src, dst)
        for _ in copy.warm():
            pass
        src.shells["shell:shared"] = {"at": "late"}
        src.shells["shell:alice:v1"] = {"at": "late"}
        copy.finish(["alice"], {}, duplicate=False)
        assert dst.shells["shell:shared"]["at"] == "late"
        assert dst.shells["shell:alice:v1"]["at"] == "late"


class TestRenamedAgent:
    def test_every_key_shape_moves_to_the_new_name(self, stores):
        src, dst = stores
        shapes = [
            "{}:scratchpad",
            "run:{}",
            "jobs:reaped:{}",
            "attach_seq:{}:reviewer",
            "{}:attached:reviewer:0:token_usage",
            'plugin-state:["{}","todo","items"]',
        ]
        for store, value in ((src, "src"), (dst, "dst")):
            store.append_event("run", "note", {"n": value})
            store.append_event("run:attached:reviewer:0", "note", {"n": value})
            for shape in shapes:
                store.state[shape.format("run")] = {"at": value}
            store.save_conversation("run", [{"role": "user", "content": value}])
        ids = _copy(src, dst, ["run"], renames={"run": "run_2"})
        assert set(ids) == {"run", "run:attached:reviewer:0"}
        for shape in shapes:
            assert dst.state[shape.format("run")] == {"at": "dst"}
            assert dst.state[shape.format("run_2")] == {"at": "src"}
        for name, value in (("run", "dst"), ("run_2", "src")):
            assert dst.load_conversation(name)[0]["content"] == value
            for namespace in (name, f"{name}:attached:reviewer:0"):
                assert [e["n"] for e in dst.get_events(namespace)] == [value]


class TestChannels:
    def test_messages_are_appended_once(self, stores):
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

    def test_one_failing_part_is_told_in_the_chat_and_the_others_come(
        self, stores, monkeypatch
    ):
        src, dst = stores
        src.save_job("j1", {"state": "done"})

        def refuse(*_args, **_kwargs):
            raise OSError("disk")

        monkeypatch.setattr(dst, "append_channel_messages", refuse)
        src.save_channel_message("ops", {"sender": "a", "content": "x"})
        copy = RecordCopy(src, dst, {"alice": "alice-2"})
        copy.finish(["alice"], {}, duplicate=False)
        assert dst.load_job("j1")["state"] == "done"
        [note] = dst.get_events("alice-2")
        assert (note["type"], note["others"]) == ("file_note", 1)
        assert note["file"] == str(src.path)
