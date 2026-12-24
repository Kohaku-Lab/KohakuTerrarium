"""``external/harness.py``: open / close, and harness state across resume."""

from contextlib import closing

import pytest

from kohakuterrarium.errors import TurnError
from kohakuterrarium.external import harness as harness_module
from kohakuterrarium.external.harness import HARNESS_STATE_SUFFIX
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build

KEY = f"ext:{HARNESS_STATE_SUFFIX}"


class NoResume(ScriptedExternalCreature):
    interfaces = ScriptedExternalCreature.interfaces - {"resume"}


class FlakyOpen(ScriptedExternalCreature):
    failures = 1

    async def open_harness(self):
        self.calls.append("open-attempt")
        if self.failures:
            self.failures -= 1
            raise RuntimeError("harness not reachable")
        await super().open_harness()


class TestLifecycle:
    async def test_opens_after_start_and_closes_after_stop(self):
        creature, _ = build()
        await creature.start()
        assert creature.calls == ["open"]
        await creature.run("x")
        await creature.stop()
        assert creature.calls == ["open", "close"]
        await creature.start()
        await creature.stop()
        assert creature.calls == ["open", "close", "open", "close"]

    async def test_a_failed_open_is_retried_by_the_next_turn(self):
        creature, _ = build(FlakyOpen)
        async with creature:
            assert creature.calls == ["open-attempt"]
            result = await creature.run("x")
        assert result.text == "echo: x"
        assert creature.calls == ["open-attempt", "open-attempt", "open", "close"]

    async def test_a_harness_that_never_opens_fails_turns_cleanly(self):
        creature, _ = build(FlakyOpen)
        creature.failures = 5
        async with creature:
            with pytest.raises(TurnError, match="not reachable"):
                await creature.run("x")
        assert creature.received == []


class TestResume:
    async def test_state_round_trips_through_the_session(self, tmp_path):
        path = str(tmp_path / "s.kohakutr")
        with closing(SessionStore(path)) as store:
            first, _ = build()
            first.attach_session_store(store)
            async with first:
                await first.run("a")
                await first.run("b")
            assert store.state[KEY]["state"] == {"counter": 2}

        with closing(SessionStore(path)) as store:
            second, _ = build()
            second.attach_session_store(store)
            second._turn_index, second._branch_id = 2, 1  # as resume restores them
            async with second:
                assert second.restored == {"counter": 2}
                await second.run("c")
            assert second.calls[:2] == ["open", "restore"]
            assert store.state[KEY]["state"] == {"counter": 3}

    async def test_state_is_restored_when_the_store_arrives_after_start(self, tmp_path):
        path = str(tmp_path / "s.kohakutr")
        with closing(SessionStore(path)) as store:
            first, _ = build()
            first.attach_session_store(store)
            async with first:
                await first.run("a")
        with closing(SessionStore(path)) as store:
            second, _ = build()
            second._turn_index, second._branch_id = 1, 1  # as resume restores them
            async with second:
                assert second.restored is None
                second.attach_session_store(store)
                await second.run("b")
            assert second.restored == {"counter": 1}
            assert second.received[-1][0].text == "b"

    async def test_state_from_a_later_turn_or_other_branch_is_not_restored(
        self, tmp_path
    ):
        path = str(tmp_path / "s.kohakutr")
        with closing(SessionStore(path)) as store:
            first, _ = build()
            first.attach_session_store(store)
            async with first:
                await first.run("a")
            saved = dict(store.state[KEY])
            assert (saved["turn_index"], saved["branch_id"]) == (1, 1)
            for turn, branch in ((5, 1), (1, 2)):
                store.state[KEY] = {**saved, "turn_index": turn, "branch_id": branch}
                again, _ = build()
                again.attach_session_store(store)
                again._turn_index, again._branch_id = 1, 1
                async with again:
                    pass
                assert again.restored is None and "restore" not in again.calls

    @pytest.mark.parametrize(
        ("anywhere", "fails", "told"),
        [(False, False, [True]), (True, False, []), (True, True, [True])],
        ids=["of its machine", "of a service", "of a service that lost it"],
    )
    async def test_a_state_from_another_machine(
        self, tmp_path, monkeypatch, store, anywhere, fails, told
    ):
        class Program(ScriptedExternalCreature):
            resumes_anywhere = anywhere

            async def restore_harness(self, state):
                if fails:
                    raise LookupError("no such conversation")
                await super().restore_harness(state)

        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "one"))
        first, _ = build(Program)
        first.attach_session_store(store)
        async with first:
            await first.run("a")
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
        second, out = build(Program)
        second.attach_session_store(store)
        second._turn_index, second._branch_id = 1, 1  # as resume restores them
        async with second:
            assert (await second.run("b")).text == "echo: b"
            await second.run("c")
        notes = [one["note"] for one in out.of("file_note")]
        assert [note["elsewhere"] for note in notes] == told
        assert {note["kind"] for note in notes} <= {"new_conversation"}
        assert (second.restored is None) == bool(told)

    async def test_a_conversation_that_is_gone_is_told(self, store):
        class Program(ScriptedExternalCreature):
            async def restore_harness(self, state):
                raise LookupError("no such conversation")

        first, _ = build()
        first.attach_session_store(store)
        async with first:
            await first.run("a")
        second, out = build(Program)
        second.attach_session_store(store)
        second._turn_index, second._branch_id = 1, 1  # as resume restores them
        async with second:
            await second.run("b")
        [note] = [one["note"] for one in out.of("file_note")]
        assert (note["kind"], note["elsewhere"]) == ("new_conversation", False)

    async def test_restore_ignores_event_id_renumbering(self, store):
        store.state[KEY] = {
            "state": {"counter": 3},
            "turn_index": 0,
            "branch_id": 0,
            "event_id": 10_000,
        }
        creature, _ = build()
        creature.attach_session_store(store)
        async with creature:
            pass
        assert creature.restored == {"counter": 3}

    async def test_a_failing_close_does_not_fail_stop(self):
        class BadClose(ScriptedExternalCreature):
            async def close_harness(self):
                raise RuntimeError("socket already gone")

        creature, _ = build(BadClose)
        await creature.start()
        await creature.stop()
        assert creature.is_running is False
        assert creature._harness_open is False

    async def test_without_resume_nothing_is_saved_or_restored(self, store):
        store.state[KEY] = {"state": {"counter": 4}, "turn_index": 0, "branch_id": 0}
        creature, _ = build(NoResume)
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        assert creature.restored is None
        assert store.state[KEY]["state"] == {"counter": 4}

    async def test_a_failing_state_write_does_not_break_the_turn(
        self, store, monkeypatch
    ):
        def broken(*args):
            raise OSError("disk full")

        monkeypatch.setattr(harness_module, "_save_record", broken)
        creature, out = build()
        creature.attach_session_store(store)
        async with creature:
            result = await creature.run("x")
        assert result.text == "echo: x"
        assert out.processing_ends == 1
        assert creature.calls[-1] == "close"

    async def test_a_failing_restore_starts_fresh_instead_of_failing_turns(self, store):
        class BadRestore(ScriptedExternalCreature):
            async def restore_harness(self, state):
                raise RuntimeError("thread expired")

        store.state[KEY] = {"state": {"counter": 1}, "turn_index": 0, "branch_id": 0}
        creature, _ = build(BadRestore)
        async with creature:
            creature.attach_session_store(store)
            result = await creature.run("x")
        assert result.text == "echo: x"
