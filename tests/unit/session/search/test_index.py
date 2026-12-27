"""Unit tests for :mod:`kohakuterrarium.session.search.index`."""

import sqlite3
from contextlib import ExitStack

import numpy as np
import pytest

import kohakuterrarium.session.search.index as index_module
from kohakuterrarium.session.conversation.chosen import persist_branch_view
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.models.embedding import BaseEmbedder, NullEmbedder
from kohakuterrarium.session.search.results import HistoryFilter
from kohakuterrarium.session.search.source_events import sourced_events
from kohakuterrarium.session.search.tables.keywords import facet_tokens
from kohakuterrarium.session.store import SessionStore

from tests.unit.session.search.former_index import write_former_index

MODES = ("fts", "semantic", "hybrid", "auto")


class Embedder(BaseEmbedder):
    """Deterministic vectors that remembers what it was asked to encode."""

    dimensions = 4
    model_name = "letters"

    def __init__(self):
        self.inputs = []

    def encode(self, texts):
        self.inputs.extend(texts)
        return np.array(
            [[1 + ord(c) % 10 for c in text[:4].ljust(4)] for text in texts],
            dtype=np.float32,
        )

    def encode_one(self, text):
        return Embedder().encode([text])[0]


def say(content, kind="user_input", **fields):
    return {"type": kind, "content": content, **fields}


def contents(hits):
    return [hit.content for hit in hits]


@pytest.fixture
def open_memory(tmp_path):
    """Open the index of one file; everything opened is closed at the end."""
    opened = []

    def build(embedder=None, *, name="mem.db", store=None):
        path = store.path if store is not None else str(tmp_path / name)
        memory = HistoryIndex(path, embedder, store=store)
        opened.append(memory)
        return memory

    yield build
    for memory in opened:
        memory.close()


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "session.kohakutr")
    store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
    yield store
    store.close(update_status=False)


class TestIndexing:
    ROWS = [
        say("fix the auth bug"),
        say("checking the login code", "text"),
        {"type": "tool_call", "name": "bash", "args": {"cmd": "grep auth"}},
    ]

    def test_only_new_events_add_blocks_and_vectors(self, open_memory):
        embedder = Embedder()
        memory = open_memory(embedder)
        assert memory.index_events("alice", self.ROWS[:1]) == 1
        assert memory.index_events("alice", self.ROWS) == 2
        assert memory.index_events("alice", self.ROWS) == 0
        assert embedder.inputs == [
            "fix the auth bug",
            "checking the login code",
            "[tool:bash] cmd=grep auth",
        ]
        assert memory.get_stats() == {
            "fts_blocks": 3,
            "vec_blocks": 3,
            "has_vectors": True,
            "dimensions": 4,
        }

    def test_nothing_to_index_adds_nothing(self, open_memory):
        memory = open_memory()
        assert memory.index_events("alice", []) == 0
        assert memory.index_events("bob", [{"type": "processing_end"}]) == 0
        assert memory.index_events("carol", self.ROWS, start_from=3) == 0
        assert memory.indexed_agents() == []
        assert isinstance(memory._embedder, NullEmbedder) and not memory.has_vectors

    def test_progress_and_round_numbers_survive_a_reopen(self, open_memory):
        rows, expected = [], []
        for turn in range(3):
            for row in (
                say(f"needle question {turn}"),
                say(f"needle answer {turn}", "text"),
                {"type": "processing_end"},
            ):
                rows.append(row)
                memory = open_memory(Embedder())
                memory.index_events("alice", rows)
                if row["type"] != "processing_end":
                    expected.append(row["content"])
                for mode in ("fts", "semantic", "hybrid"):
                    hits = memory.search("needle", mode=mode, k=20)
                    assert set(contents(hits)) == set(expected)
                    assert {hit.round_num for hit in hits} == set(range(1, turn + 2))
                memory.close()

    def test_a_long_history_is_committed_in_steps(self, open_memory, monkeypatch):
        monkeypatch.setattr(index_module, "STEP_EVENTS", 100)
        memory = open_memory()
        rows = [say(f"needle {i}") for i in range(250)]
        steps, commit = [], memory._index.commit
        monkeypatch.setattr(
            memory._index,
            "commit",
            lambda: steps.append(memory._index.cursor(0)["count"]) or commit(),
        )
        assert memory.index_events("alice", rows) == 250
        assert steps == [100, 200, 250]
        found = memory.search("needle", k=300)
        assert set(contents(found)) == {row["content"] for row in rows}

    @pytest.mark.parametrize("limit", ["STEP_ROWS", "STEP_CHARS"])
    def test_a_step_ends_at_its_row_and_size_limits(
        self, open_memory, monkeypatch, limit
    ):
        monkeypatch.setattr(index_module, limit, 1)
        memory = open_memory()
        text = "\n\n".join(f"part {i} " + "x" * 200 for i in range(3))
        rows = [say(text, "text"), say("one"), say("two")]
        assert memory.index_events("alice", rows) == 5
        assert memory._index.head["revision"] == 3
        assert len(memory.search("part", k=10)) == 3

    def test_long_events_are_read_about_once(self, open_memory):
        read = []

        class Rows(list):
            def __getitem__(self, wanted):
                found = super().__getitem__(wanted)
                read.extend(found if isinstance(wanted, slice) else [found])
                return found

        rows = Rows(say(f"needle {i} " + "x " * 5_000) for i in range(300))
        assert open_memory().index_events("alice", rows) >= 300
        assert len(read) < 3 * len(rows)

    def test_an_interrupted_step_is_not_searchable_and_is_done_again(
        self, open_memory, monkeypatch
    ):
        monkeypatch.setattr(index_module, "STEP_EVENTS", 2)
        rows = [say(f"needle {i}") for i in range(6)]
        memory = open_memory(Embedder())
        put_many, calls = memory._state.put_many, []

        def failing(items):
            calls.append(1)
            if len(calls) == 2:
                raise OSError("interrupted write")
            return put_many(items)

        with monkeypatch.context() as patch:
            patch.setattr(memory._state, "put_many", failing)
            with pytest.raises(OSError, match="interrupted write"):
                memory.index_events("alice", rows)
        assert set(contents(memory.search("needle", mode="fts"))) == {
            "needle 0",
            "needle 1",
        }
        assert memory._keywords._vault.count() == 2
        assert memory.get_stats()["fts_blocks"] == 2
        memory.close()
        memory = open_memory(Embedder())
        assert memory.index_events("alice", rows) == 6
        assert memory._keywords._vault.count() == 6
        for mode in ("fts", "semantic", "hybrid"):
            assert len(memory.search("needle", mode=mode)) == 6

    def test_interrupted_vectors_go_on_where_they_stopped(
        self, open_memory, monkeypatch
    ):
        monkeypatch.setattr(index_module, "ENCODE_ROWS", 2)
        rows = [say(f"needle {i}") for i in range(6)]

        failing = Embedder()
        encode = failing.encode

        def limited(texts):
            if len(failing.inputs) == 4:
                raise OSError("model gone")
            return encode(texts)

        failing.encode = limited
        memory = open_memory(failing)
        with pytest.raises(OSError, match="model gone"):
            memory.index_events("alice", rows)
        memory.close()
        embedder = Embedder()
        memory = open_memory(embedder)
        assert memory.get_stats()["vec_blocks"] == 4
        memory.index_events("alice", rows)
        assert embedder.inputs == ["needle 4", "needle 5"]
        assert memory.get_stats()["vec_blocks"] == 6

    def test_history_that_changed_or_shrank_is_indexed_again(self, open_memory):
        memory = open_memory(Embedder())
        memory.index_events("bob", [say("bob needle")])
        memory.index_events("alice", [say("old needle"), say("second needle", "text")])
        for rows in ([], [say("new needle")], [say("changed needle")], []):
            memory.index_events("alice", rows)
            for mode in ("fts", "semantic", "hybrid"):
                assert set(contents(memory.search("needle", mode=mode))) == {
                    "bob needle",
                    *(row["content"] for row in rows),
                }
            stats = memory.get_stats()
            assert stats["fts_blocks"] == stats["vec_blocks"] == 1 + len(rows)
            # Rows of the replaced history are gone from the table as well.
            stored = memory._keywords.read(1, memory._index.head["rows_end"] + 1)
            assert len(stored) == 1 + len(rows)

    def test_a_reset_agent_is_indexed_from_its_first_event(self, open_memory):
        memory = open_memory(Embedder())
        memory.index_events("alice", self.ROWS)
        memory.reset("alice")
        assert memory.search("login") == []
        assert memory.index_events("alice", self.ROWS) == 3
        assert memory.get_stats()["vec_blocks"] == 3
        assert len(memory.search("login", mode="fts")) == 1

    def test_a_cleared_index_starts_over(self, open_memory):
        memory = open_memory(Embedder())
        memory.index_events("alice", self.ROWS)
        other = open_memory(Embedder())
        assert other.search("login", mode="fts")
        memory.clear()
        assert memory.get_stats()["fts_blocks"] == 0
        assert other.search("login", mode="fts") == []
        assert memory.index_events("alice", self.ROWS) == 3
        assert len(other.search("login", mode="fts")) == 1

    def test_a_model_attached_later_gets_every_block(self, open_memory):
        memory = open_memory()
        memory.index_events("alice", self.ROWS[:2])
        memory.index_events("bob", [say("bob needle")])
        memory.attach_embedder(Embedder())
        assert memory.update_vectors() == 3
        hits = memory.search("needle", mode="semantic", agent="bob")
        assert contents(hits) == ["bob needle"]

    def test_vectors_of_two_models_do_not_mix(self, open_memory):
        class Other(Embedder):
            model_name = "other"

        first = open_memory(Embedder())
        first.index_events("alice", self.ROWS[:1])
        first.close()
        memory = open_memory(Other())
        assert memory.search("auth", mode="semantic") == []
        memory.index_events("alice", self.ROWS)
        assert len(memory.search("auth", mode="semantic")) == 3
        memory.close()
        back = open_memory(Embedder())
        assert len(back.search("auth", mode="semantic")) == 1

    def test_no_second_sqlite_library_opens_the_file(self, open_memory, monkeypatch):
        def refuse(*args, **kwargs):
            raise AssertionError("a second SQLite library opened a live vault")

        monkeypatch.setattr(sqlite3, "connect", refuse)
        memory = open_memory(Embedder())
        memory.index_events("alice", self.ROWS)
        memory.index_events("alice", self.ROWS[:1])
        assert len(memory.search("auth", mode="hybrid")) == 1

    def test_wrong_model_output_is_refused(self, open_memory):
        memory = open_memory(Embedder())
        memory._index_step("alice", index_module.ListedEvents(self.ROWS))
        batch = memory.vector_batch()
        with pytest.raises(ValueError, match="result count"):
            memory.store_vectors(batch, [])
        with pytest.raises(ValueError, match="dimensions"):
            memory.store_vectors(batch, np.ones((3, 7)))
        assert memory.get_stats()["vec_blocks"] == 0


class TestSeveralWriters:
    """Handles of other processes on the same file, taking turns."""

    ROWS = [say(f"needle {i}") for i in range(6)]

    @pytest.fixture
    def pair(self, open_memory, monkeypatch):
        monkeypatch.setattr(index_module, "STEP_EVENTS", 1)
        return open_memory(Embedder()), open_memory(Embedder())

    def test_steps_of_both_go_on_from_each_other(self, pair):
        source = index_module.ListedEvents(self.ROWS)
        added = [pair[i % 2]._index_step("alice", source)[0] for i in range(6)]
        assert added == [1] * 6
        for memory in pair:
            assert len(memory.search("needle", mode="fts", k=20)) == 6
            assert memory._keywords._vault.count() == 6

    @pytest.mark.parametrize("then", ["index", "reset"])
    def test_rows_an_earlier_kt_did_not_finish_are_removed(self, pair, then):
        source = index_module.ListedEvents(self.ROWS)
        one, other = pair
        one._index_step("alice", source)
        other._index_step("alice", source)

        one._keywords.insert([("needle", facet_tokens(0, 0, 0, 0), {"group": 0})])
        if then == "reset":
            other.reset("alice")
        other.index_events("alice", self.ROWS)
        for memory in pair:
            found = contents(memory.search("needle", mode="fts", k=20))
            assert sorted(found) == [row["content"] for row in self.ROWS]

    def test_vectors_somebody_else_stored_first_are_not_stored_twice(self, pair):
        one, other = pair
        one._index_step("alice", index_module.ListedEvents(self.ROWS))
        batch = one.vector_batch()
        other.index_events("alice", self.ROWS)
        assert not one.store_vectors(batch, np.ones((1, 4)))
        assert one.vector_batch() is None
        assert one.get_stats()["vec_blocks"] == 6

    def test_vectors_of_a_replaced_index_are_not_stored(self, pair):
        one, other = pair
        one._index_step("alice", index_module.ListedEvents(self.ROWS))
        batch = one.vector_batch()
        other.clear()
        other._index_step("alice", index_module.ListedEvents([say("new needle")]))
        assert not one.store_vectors(batch, np.ones((1, 4)))
        assert one.get_stats()["vec_blocks"] == 0

    def test_a_reader_behind_the_writer_does_not_start_the_index_over(
        self, open_memory, store
    ):
        store.append_event("alice", "user_input", {"content": "needle 0"})
        store.flush()
        behind = SessionStore.open_readonly(store.path)
        try:
            assert behind.event_count("alice") == 1
            store.append_event("alice", "user_input", {"content": "needle 1"})
            store.flush()
            open_memory(store=store).update("alice")
            memory = open_memory(store=behind)
            assert memory.update("alice") == 0
            assert memory._index.head["sweep_from"] == 0
            assert len(memory.search("needle")) == 2
        finally:
            behind.close()

    def test_what_is_indexed_can_be_read_in_the_file(self, open_memory, tmp_path):
        """A forced end leaves no index of events that are lost."""
        path = tmp_path / "slow.kohakutr"
        with ExitStack() as stack:
            store = SessionStore(path, flush_every_n_seconds=600.0)
            stack.callback(store.close)
            store.append_event("alice", "user_input", {"content": "needle"})
            open_memory(store=store).update("alice")
            other = SessionStore.open_readonly(path)
            stack.callback(other.close)
            assert other.event_count("alice") == 1

    def test_events_that_cannot_be_written_yet_start_no_index_over(
        self, open_memory, tmp_path
    ):
        path = tmp_path / "held.kohakutr"
        with ExitStack() as stack:
            store = SessionStore(path, writer_lock=True, flush_every_n_seconds=600.0)
            stack.callback(store.close)
            store.append_event("alice", "user_input", {"content": "needle 0"})
            store.flush()
            with store.soon():
                store.append_event("alice", "user_input", {"content": "needle 1"})
                open_memory(Embedder(), store=store).update("alice")
                other = SessionStore.open_readonly(path)
                stack.callback(other.close)
                assert other.event_count("alice") == 1
                paid = Embedder()
                memory = open_memory(paid, store=other)
                memory.update("alice")
                assert (paid.inputs, len(memory.search("needle", "fts"))) == ([], 2)


class TestStoredHistory:
    def test_update_reads_the_store_and_reports_each_step(
        self, open_memory, store, monkeypatch
    ):
        monkeypatch.setattr(index_module, "STEP_EVENTS", 2)
        for n in range(5):
            store.append_event("alice", "user_input", {"content": f"needle {n}"})
        memory = open_memory(Embedder(), store=store)
        steps = []
        assert memory.update("alice", lambda *step: steps.append(step)) == 5
        assert steps == [
            ("events", 2, 5),
            ("events", 4, 5),
            ("events", 5, 5),
            ("vectors", 5, 5),
        ]
        assert memory.event_coverage(["alice"]) == (5, 5)
        assert memory.vector_coverage() == (5, 5)
        store.append_event("alice", "user_input", {"content": "fresh needle"})
        assert memory.event_coverage(["alice"]) == (5, 6)
        assert memory.update("alice") == 1

    def test_an_agent_without_events_reports_no_progress_and_is_not_added(
        self, open_memory, store
    ):
        memory = open_memory(store=store)
        steps = []
        assert memory.update("alice", lambda *step: steps.append(step)) == 0
        assert steps == [("events", 0, 0)]
        assert memory.event_coverage(["alice"]) == (0, 0)

    def test_blocks_indexed_without_their_rows_are_bound_when_a_store_reads_them(
        self, open_memory, store
    ):
        store.append_event("alice", "user_input", {"content": "needle"})
        loose = open_memory(name="session.kohakutr")
        loose.index_events("alice", store.get_events("alice"))
        assert loose.search("needle")[0].source_ref == ""
        memory = open_memory(store=store)
        memory.update("alice")
        (hit,) = memory.search("needle")
        assert store.events[hit.source_ref]["content"] == "needle"
        # A sourced list on its own reads as a continuation, not as new history.
        assert memory.index_events("alice", sourced_events(store, "alice")) == 0

    def test_a_branch_change_moves_no_rows_and_encodes_nothing(
        self, open_memory, store
    ):
        for branch, text in ((1, "needle older"), (2, "needle latest")):
            store.append_event(
                "alice",
                "user_input",
                {"content": text},
                turn_index=1,
                branch_id=branch,
                parent_branch_path=[],
            )
        embedder = Embedder()
        memory = open_memory(embedder, store=store)
        memory.update("alice")
        revision, encoded = memory._index.head["revision"], len(embedder.inputs)
        for view, expected in (
            (None, "needle latest"),
            ({1: 1}, "needle older"),
            ({1: 2}, "needle latest"),
        ):
            persist_branch_view(store, "alice", view)
            assert memory.update("alice") == 0
            for mode in MODES:
                assert contents(memory.search("needle", mode=mode)) == [expected]
        assert memory._index.head["revision"] == revision
        assert len(embedder.inputs) == encoded

    @pytest.mark.parametrize(
        "rows,live",
        [
            # A new root replaces the old one and everything after it.
            (
                [("old", 1, 1, None), ("child", 2, 1, [[1, 1]]), ("new", 1, 2, None)],
                ["new"],
            ),
            # An event without a path belongs to the newest line before it.
            (
                [
                    ("root", 1, 2, None),
                    ("selected", 2, 1, [[1, 2]]),
                    ("incompatible", 2, 3, [[1, 1]]),
                    ("late", 3, 1, None),
                ],
                ["root", "selected"],
            ),
            # A path that names a sibling recorded only later.
            ([("child", 2, 1, [[1, 1]]), ("parent", 1, 2, None)], ["parent"]),
        ],
    )
    def test_only_the_live_branch_is_found(self, open_memory, rows, live):
        events = [
            {
                **say(f"needle {text}"),
                "turn_index": turn,
                "branch_id": branch,
                **({} if path is None else {"parent_branch_path": path}),
            }
            for text, turn, branch, path in rows
        ]
        at_once, in_steps = open_memory(name="a.db"), open_memory(name="b.db")
        at_once.index_events("alice", events)
        for end in range(1, len(events) + 1):
            in_steps.index_events("alice", events[:end])
        for memory in (at_once, in_steps):
            found = memory.search("needle")
            assert sorted(contents(found)) == sorted(f"needle {t}" for t in live)


class TestSearch:
    @pytest.fixture
    def memory(self, open_memory):
        memory = open_memory(Embedder())
        memory.index_events(
            "alice",
            [
                say("fix the postgres login"),
                {
                    "type": "tool_call",
                    "name": "bash",
                    "args": {"command": "psql login"},
                },
                {"type": "tool_result", "name": "bash", "output": "login denied"},
                {"type": "tool_result", "name": "read", "output": "login page"},
                say("next: look at the login form"),
                say("the login form is fine", "text"),
                say("login again"),
            ],
        )
        memory.index_events("bob", [say("bob asks about login")])
        return memory

    def test_keyword_search_ranks_the_matching_block_first(self, memory):
        (hit,) = memory.search("postgres", mode="fts")
        assert hit.content == "fix the postgres login"
        assert (hit.agent, hit.block_type, hit.round_num) == ("alice", "user", 1)
        assert memory.search("postgres", mode="hybrid")[0].content == hit.content

    @pytest.mark.parametrize("mode", MODES)
    def test_filters_apply_before_ranking(self, memory, mode):
        def found(k=20, **wanted):
            hits = memory.search(
                "login", mode=mode, k=k, wanted=HistoryFilter.of(**wanted)
            )
            return {(hit.agent, hit.content) for hit in hits}

        assert len(found()) == 8
        assert found(k=1, agent="bob") == {("bob", "bob asks about login")}
        assert {c for _, c in found(types=["tool_result"])} == {
            "[result:bash] login denied",
            "[result:read] login page",
        }
        assert {c for _, c in found(tool="bash")} == {
            "[tool:bash] command=psql login",
            "[result:bash] login denied",
        }
        assert {c for _, c in found(tool="bash", types="tool_call")} == {
            "[tool:bash] command=psql login"
        }
        assert {c for _, c in found(first_round=2, last_round=2)} == {
            "next: look at the login form",
            "the login form is fine",
        }
        assert {c for _, c in found(first_round=3)} == {"login again"}
        assert len(found(last_round=1)) == 5
        assert found(agent="ghost") == found(tool="ghost") == set()
        assert found(first_round=9) == found(first_round=3, last_round=2) == set()

    @pytest.mark.parametrize("mode", MODES)
    def test_no_more_than_k_results(self, memory, mode):
        assert len(memory.search("login", mode=mode, k=1)) == 1
        assert memory.search("login", mode=mode, k=0) == []

    def test_a_question_finds_events_that_hold_part_of_it(self, memory):
        hits = memory.search("why was the postgres server slow?", mode="fts")
        assert contents(hits) == ["fix the postgres login"]
        assert "some of them" in hits.warning
        assert memory.search("postgres login", mode="fts").warning is None
        assert memory.search("unheard of", mode="fts") == []

    def test_whole_matches_come_before_partial_ones(self, memory):
        hits = memory.search("login form", mode="fts", k=8)
        assert all("login form" in content for content in contents(hits[:2]))
        assert len(hits) == 8 and hits.warning is None

    def test_a_part_of_a_chinese_sentence_is_found(self, open_memory):
        memory = open_memory(name="cjk.db")
        text = "琥珀生態瓶的搜尋功能很慢"
        memory.index_events("alice", [say(text), say("其他內容")])
        for query in ("搜尋", "生態瓶", "搜尋為什麼慢"):
            assert contents(memory.search(query)) == [text]

    def test_earlier_searches_take_no_place_in_the_results(self, open_memory):
        rows = [say("the speed was 31.93")]
        for name in ("search_history", "search_memory"):
            rows.append({"type": "tool_call", "name": name, "args": {"query": "31.93"}})
            rows.append({"type": "tool_result", "name": name, "output": "31.93"})
        memory = open_memory(Embedder(), name="echo.db")
        memory.index_events("alice", rows * 10)
        assert memory.get_stats()["fts_blocks"] == 10
        for mode in MODES:
            hits = memory.search("31.93", mode=mode, k=20)
            assert set(contents(hits)) == {"the speed was 31.93"}


class TestFormerIndex:
    def test_it_is_replaced_and_removed_when_the_history_is_read(
        self, open_memory, store
    ):
        store.append_event("alice", "user_input", {"content": "needle"})
        write_former_index(
            store.path, {"alice": ["needle"]}, vectors={"needle": [1, 0, 0]}
        )
        memory = open_memory(store=store)
        assert memory.outdated and memory.has_vectors
        assert memory.get_stats()["fts_blocks"] == 1
        assert memory.get_stats()["vec_blocks"] == 1
        assert memory.search("needle") == []
        assert memory.update("alice") == 1
        assert not memory.outdated and not memory._previous.exists
        assert contents(memory.search("needle")) == ["needle"]
        memory.close()
        again = open_memory(store=store)
        assert not again._previous.exists and not again.has_vectors

    def test_its_vectors_are_used_again_for_the_model_that_made_them(
        self, open_memory, store, monkeypatch
    ):
        monkeypatch.setattr(index_module, "_REUSE_ROWS", 1)
        for text in ("kept", "also kept", "new"):
            store.append_event("alice", "user_input", {"content": text})
        store.state["embedding_config"] = {"provider": "api", "model": "letters"}
        write_former_index(
            store.path,
            {"alice": ["kept", "also kept"]},
            vectors={"kept": [1, 0, 0, 0], "also kept": [0, 1, 0, 0]},
        )
        # Without a model at hand the vectors wait for one.
        plain = open_memory(store=store)
        plain.update("alice")
        assert plain._previous.exists
        plain.close()
        embedder = Embedder()
        memory = open_memory(embedder, store=store)
        memory.update("alice")
        assert embedder.inputs == ["new"]
        assert not memory._previous.exists
        scan = memory.scan_vectors([0, 1, 0, 0], 1)
        while scan.step():
            pass
        assert contents(memory.results(scan.hits())) == ["also kept"]

    @pytest.mark.parametrize(
        "config",
        [
            None,
            {"provider": "api", "model": "other"},
            {"provider": "model2vec", "model": "letters"},
        ],
    )
    def test_other_vectors_are_made_new(self, open_memory, store, config):
        store.append_event("alice", "user_input", {"content": "kept"})
        store.state["embedding_config"] = config
        write_former_index(
            store.path, {"alice": ["kept"]}, vectors={"kept": [1, 0, 0, 0]}
        )
        embedder = Embedder()
        memory = open_memory(embedder, store=store)
        memory.update("alice")
        assert embedder.inputs == ["kept"]
        assert not memory._previous.exists

    def test_agents_of_both_layouts_are_named(self, open_memory, store):
        write_former_index(store.path, {"bob": ["x"]}, vectors={"x": [1, 0]})
        memory = open_memory(store=store)
        assert memory.indexed_agents() == ["bob"]
