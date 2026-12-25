"""``external/harness.py``: open / close, and harness state across resume."""

import pytest

from kohakuterrarium.errors import TurnError
from kohakuterrarium.external import harness as harness_module
from kohakuterrarium.external.harness import HARNESS_STATE_SUFFIX
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build

KEY = f"ext:{HARNESS_STATE_SUFFIX}"


def _resumed(cls, store=None, *, turn=1):
    """A creature that continues a session after ``turn``, as resume leaves it."""
    creature, out = build(cls)
    if store is not None:
        creature.attach_session_store(store)
    creature._turn_index, creature._branch_id = turn, 1
    return creature, out


@pytest.fixture
async def saved(store):
    """A session in which the harness has done one turn."""
    creature, _ = build()
    creature.attach_session_store(store)
    async with creature:
        await creature.run("a")
    assert store.state[KEY]["state"] == {"counter": 1}
    return store


class FlakyOpen(ScriptedExternalCreature):
    failures = 1

    async def open_harness(self):
        self.calls.append("open-attempt")
        if self.failures:
            self.failures -= 1
            raise RuntimeError("harness not reachable")
        await super().open_harness()


async def test_every_start_opens_and_every_stop_closes():
    creature, _ = build()
    for _ in range(2):
        await creature.start()
        await creature.run("x")
        await creature.stop()
    assert creature.calls == ["open", "close", "open", "close"]


async def test_a_failed_open_is_retried_by_the_next_turn():
    creature, _ = build(FlakyOpen)
    creature.failures = 2
    async with creature:
        with pytest.raises(TurnError, match="not reachable"):
            await creature.run("x")
        assert creature.received == []
        assert (await creature.run("y")).text == "echo: y"
    assert creature.calls == ["open-attempt"] * 3 + ["open", "close"]


async def test_state_is_restored_when_the_store_arrives_after_start(saved):
    creature, _ = _resumed(ScriptedExternalCreature)
    async with creature:
        assert creature.restored is None
        creature.attach_session_store(saved)
        await creature.run("b")
    assert creature.restored == {"counter": 1}
    assert saved.state[KEY]["state"] == {"counter": 2}


@pytest.mark.parametrize("cursor", [{"turn_index": 5}, {"branch_id": 2}], ids=str)
async def test_state_from_a_later_turn_or_other_branch_is_not_restored(saved, cursor):
    saved.state[KEY] = {**saved.state[KEY], **cursor}
    creature, _ = _resumed(ScriptedExternalCreature, saved)
    async with creature:
        pass
    assert creature.restored is None and "restore" not in creature.calls


async def test_a_state_without_a_machine_is_restored(store):
    """What a KT that did not note the machine has saved."""
    store.state[KEY] = {"state": {"counter": 3}, "turn_index": 0, "branch_id": 0}
    creature, _ = build()
    creature.attach_session_store(store)
    async with creature:
        pass
    assert creature.restored == {"counter": 3}


@pytest.mark.parametrize(
    "moved, anywhere, fails, told",
    [
        (True, False, False, [True]),
        (True, True, False, []),
        (True, True, True, [True]),
        (False, False, True, [False]),
    ],
    ids=[
        "of its machine",
        "of a service",
        "of a service that lost it",
        "lost on this machine",
    ],
)
async def test_the_user_is_told_when_the_harness_begins_anew(
    tmp_path, monkeypatch, store, moved, anywhere, fails, told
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
    if moved:
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
    second, out = _resumed(Program, store)
    async with second:
        assert (await second.run("b")).text == "echo: b"
        await second.run("c")
    notes = [one["note"] for one in out.of("file_note")]
    assert [(n["kind"], n["elsewhere"]) for n in notes] == [
        ("new_conversation", elsewhere) for elsewhere in told
    ]
    assert (second.restored is None) == bool(told)


async def test_the_user_is_told_when_the_harness_loses_its_conversation_while_it_runs(
    store,
):
    asked: list[str] = []

    async def loses(creature, inputs):
        creature.host.begins_anew()
        asked.append(creature.host.system_prompt())

    creature, out = build(turns=[[("text", "a")], [loses, ("text", "b")]])
    creature.attach_session_store(store)
    async with creature:
        await creature.run("a")
        creature.set_system_prompt_section("rule", "Speak softly.")
        creature.refresh_system_prompt()
        await creature.run("b")
        assert [one["note"]["kind"] for one in out.of("file_note")] == [
            "new_conversation"
        ]
        await creature.run("c")
    # The prompt of the new conversation has what the former one was told later.
    assert "Speak softly." in asked[0]
    assert len(out.of("file_note")) == 1
    assert store.state[KEY]["state"] == {"counter": 3}


async def test_without_resume_nothing_is_saved_or_restored(saved):
    class NoResume(ScriptedExternalCreature):
        interfaces = ScriptedExternalCreature.interfaces - {"resume"}

    creature, _ = _resumed(NoResume, saved)
    async with creature:
        await creature.run("x")
    assert creature.restored is None
    assert saved.state[KEY]["state"] == {"counter": 1}


async def test_a_failing_state_write_or_close_breaks_neither_turn_nor_stop(
    store, monkeypatch
):
    class BadClose(ScriptedExternalCreature):
        async def close_harness(self):
            await super().close_harness()
            raise RuntimeError("socket already gone")

    def broken(*args):
        raise OSError("disk full")

    monkeypatch.setattr(harness_module, "_save_record", broken)
    creature, out = build(BadClose)
    creature.attach_session_store(store)
    async with creature:
        assert (await creature.run("x")).text == "echo: x"
    assert out.processing_ends == 1
    assert creature.calls == ["open", "close"] and not creature.is_running


class Limit(BasePlugin):
    name = "limit"
    reached = False

    async def on_request(self):
        return StopTurn("the limit is reached") if self.reached else None


async def test_what_a_limit_kept_from_the_harness_waits_in_the_session(store):
    """It must be told after a restart of KT too, once, and not in a fork cut before it."""
    limit = Limit()

    async def told(turn: int, message: str) -> list[str]:
        creature, _ = _resumed(ScriptedExternalCreature, store, turn=turn)
        creature.plugins.register(limit)
        async with creature:
            await creature.run(message)
        return [one.text for one in creature.received[0]] if creature.received else []

    limit.reached = True
    assert await told(5, "count the crates") == []
    limit.reached = False
    said = await told(1, "another way")
    assert len(said) == 1 and "another way" in said[0]

    limit.reached = True
    assert await told(5, "count the crates") == []
    assert await told(6, "and the lids") == []
    limit.reached = False
    said = await told(7, "go on")
    assert len(said) == 3 and "crates" in said[0] and "go on" in said[2]
    assert "crates" not in str(await told(8, "and now?"))
