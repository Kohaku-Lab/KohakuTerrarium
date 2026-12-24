"""SessionReadView reads one file through handles of its own and changes nothing."""

import sqlite3
from contextlib import closing

import pytest

from kohakuterrarium.session.errors import SessionNotReadyError, SessionViewClosedError
from kohakuterrarium.session.occupancy.gate import (
    GATE,
    REASON_LEGACY_ENROLLED,
    REASON_LEGACY_RELEASE_UNCERTAIN,
    try_fast,
)
from kohakuterrarium.session.readonly import view as view_mod
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.store import SessionStore
from tests.unit.session.readonly.files import (
    NESTED,
    assert_idle,
    damage,
    family,
    fill,
    waits_for_its_holder,
)
from tests.unit.session.store.joined.conftest import add_turn, manifest


def _said(reader, prefix="alice:e"):
    return [event["content"] for _, event in reader.items("events", prefix=prefix)]


class TestReads:
    def test_a_session_that_runs_is_read_to_its_last_event(self, tmp_path):
        path = tmp_path / "s %20 #.kohakutr"
        with closing(SessionStore(path)) as store:
            fill(store)
            store.append_event("alice", "text", {"content": "just now"})
            with SessionReadView(path.as_uri()) as reader:
                assert _said(reader) == ["first", "second", "just now"]
                assert reader.load_meta()["agents"] == ["alice", "discovered"]
                assert reader.load_meta(discover_agents=False)["agents"] == ["alice"]
                assert reader.get("meta", "nested") == NESTED
                store.meta["nested"] = "changed"
                assert reader.get("meta", "nested") == "changed"
                assert reader.get("state", "missing", "default") == "default"
                [(_, message)] = reader.items("channels", prefix="team:m")
                assert message["content"] == "to all"
                for refused in (
                    lambda: reader.get("other", "key"),
                    lambda: list(reader.items("other")),
                ):
                    with pytest.raises(ValueError, match="unsupported session table"):
                        refused()

    def test_a_closed_file_is_read_and_left_as_it_is(self, session):
        before = family(session)
        with SessionReadView(session) as reader:
            assert reader.get("meta", "nested") == NESTED
            assert reader.load_meta()["agents"] == ["alice", "discovered"]
            assert reader.get("conversation", "alice")[0]["content"] == "second"
            keys = [key for key, _ in reader.items("events")]
            assert keys == sorted(keys)
        assert family(session) == before
        assert_idle(session)

    def test_a_history_recorded_under_two_names_is_read_as_one(self, tmp_path):
        path = tmp_path / "renamed.kohakutr"
        with closing(SessionStore(path)) as store:
            store.init_meta("s", "agent", "", ".", ["alpha"])
            add_turn(store, "alpha", 1, "one")
            add_turn(store, "gamma", 2, "two")
            renamed = ("alpha_0011aabb", "gamma", "alpha")
            store.meta["live_graph_manifest"] = manifest(renamed)
        with SessionReadView(path) as reader:
            assert reader.load_meta()["agents"] == ["alpha"]
            rows = [event for _, event in reader.items("events", prefix="alpha:e")]
            asked = [row["content"] for row in rows if row["type"] == "user_message"]
            assert asked == ["one", "two"]

    def test_reads_of_several_tables_may_take_turns(self, session):
        with SessionReadView(session) as reader:
            events, again = reader.items("events"), reader.items("events")
            meta = reader.items("meta")
            seen = [next(events), next(events)]
            first = [next(again), next(meta)]
            assert reader.get("meta", "nested") == NESTED
            seen += events
            assert [event["content"] for _, event in seen] == [
                "private",
                "first",
                "second",
                "new agent",
            ]
            assert [first[0], *again] == seen
            assert dict([first[1], *meta])["nested"] == NESTED

    @pytest.mark.parametrize("table", ["", "CREATE TABLE unrelated(x INTEGER)"])
    def test_a_file_without_the_tables_reads_as_empty(self, tmp_path, table):
        path = tmp_path / "other.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute(table)
            db.commit()
        with SessionReadView(path) as reader:
            assert reader.get("meta", "nested", "DEFAULT") == "DEFAULT"
            assert list(reader.items("conversation")) == []
            assert reader.load_meta() == {"agents": []}
        assert_idle(path)

    def test_rows_that_cannot_be_read_or_placed_are_left_out(self, session):
        damage(session, "meta", "nested")
        damage(session, "events", "alice:e000000")
        with closing(sqlite3.connect(session)) as db:
            db.execute(
                "INSERT INTO events (key, value) SELECT ?, value FROM events LIMIT 1",
                (b"orphan",),
            )
            db.commit()
        with SessionReadView(session) as reader:
            assert reader.get("meta", "nested", "DEFAULT") == "DEFAULT"
            assert reader.get("meta", "session_id") == "sess"
            assert _said(reader) == ["second"]
            assert reader.load_meta()["agents"] == ["alice", "discovered"]
        assert_idle(session)

    @pytest.mark.parametrize("table", ["meta", "state", "messages"])
    def test_a_damaged_row_reads_like_an_absent_one(self, session, table):
        with closing(SessionStore(session)) as store:
            store.state["whole"] = store.state["broken"] = 1
        with closing(sqlite3.connect(session)) as db, db:
            put = f"INSERT OR REPLACE INTO {table} (key, value) VALUES (?, ?)"
            db.execute(put, (b"broken", b"\x89K\x01\x01"))
        with SessionReadView(session) as reader:
            assert reader.get(table, "broken", "DEFAULT") == "DEFAULT"
        assert_idle(session)

    def test_a_missing_file_is_not_created(self, tmp_path):
        path = tmp_path / "missing.kohakutr"
        with pytest.raises(FileNotFoundError):
            SessionReadView(path)
        assert not path.exists()
        assert not GATE.snapshot(path).registered

    def test_a_file_deleted_under_an_open_view_is_missing(self, session):
        """Who resumes a session that is being deleted is told that it is gone."""
        with SessionReadView(session) as view:
            session.unlink()
            with pytest.raises(FileNotFoundError):
                view.has_rows("meta")

    def test_a_file_that_is_no_database_is_let_go(self, tmp_path):
        path = tmp_path / "garbage.kohakutr"
        path.write_bytes(b"not a database")
        with SessionReadView(path) as reader:
            with pytest.raises(Exception, match="not a database"):
                reader.get("meta", "nested")
        assert_idle(path)


class TestLifecycle:
    def test_a_closed_view_answers_nothing_and_ends_what_was_begun(self, session):
        reader = SessionReadView(session)
        events = reader.items("events")
        next(events)
        reader.close()
        assert list(events) == []
        for call in (
            lambda: reader.get("meta", "nested"),
            lambda: list(reader.items("events")),
            reader.load_meta,
        ):
            with pytest.raises(SessionViewClosedError):
                call()
        reader.close()
        assert_idle(session)

    def test_a_view_backs_off_while_a_store_is_still_opening(
        self, session, monkeypatch
    ):
        refused = []
        real_open = SessionStore._open_tables

        def open_and_read(self):
            with pytest.raises(SessionNotReadyError) as caught:
                SessionReadView(session)
            refused.append(caught.value)
            real_open(self)

        monkeypatch.setattr(SessionStore, "_open_tables", open_and_read)
        SessionStore(session).close()
        assert len(refused) == 1
        assert_idle(session)

    def test_a_failed_close_is_told_and_never_hides_another_error(
        self, session, monkeypatch
    ):
        close_error = RuntimeError("close failed")

        def failing(handle):
            handle.close()
            raise close_error

        monkeypatch.setattr(view_mod, "dispose", failing)
        with pytest.raises(KeyError) as caught:
            with SessionReadView(session) as reader:
                reader.get("meta", "nested")
                raise KeyError("body")
        assert caught.value.__cause__ is close_error
        with pytest.raises(RuntimeError, match="close failed"):
            with SessionReadView(session) as reader:
                reader.get("meta", "nested")
        admitted = try_fast(session, eligible=True)
        assert admitted.reason == REASON_LEGACY_RELEASE_UNCERTAIN


class TestOccupancy:
    def test_a_store_an_index_and_a_view_hold_the_file_together(self, session):
        with closing(SessionStore(session)), closing(HistoryIndex(str(session))):
            with SessionReadView(session) as reader:
                assert reader.get("meta", "session_id") == "sess"
                assert GATE.snapshot(session).legacy_active == 3
            assert GATE.snapshot(session).legacy_active == 2
        with SessionReadView(session):
            refused = try_fast(session, eligible=True)
            assert refused.reason == REASON_LEGACY_ENROLLED
        assert_idle(session)

    def test_who_holds_the_file_alone_is_waited_for(self, session):
        def read():
            with SessionReadView(session) as reader:
                return reader.get("meta", "session_id")

        with waits_for_its_holder(session, read) as results:
            assert results == ["sess"]
