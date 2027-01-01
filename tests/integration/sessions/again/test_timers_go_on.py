"""Timers of a session that ends and comes back: what was left of an interval is left."""

import asyncio
import time

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.modules.trigger import timer
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until

HOURS = 3600.0
FERN = """
name: fern
system_prompt: You water plants.
tools: []
triggers:
  - {name: water, type: timer, interval: 14400, prompt: Water}
  - {name: greet, type: timer, interval: 14400, immediate: true, prompt: Greet}
"""


def _due(creature) -> dict[str, float]:
    """In how many hours each timer wakes the creature."""
    now, times = time.time(), creature.agent.trigger_manager.clock_times()
    return {name: (at - now) / HOURS for name, at in times.items()}


async def test_a_timer_goes_on_where_it_was(tmp_path):
    """Fault: every start of KT begins each interval anew, so that a timer of four hours
    never fires where KT starts more often than that."""
    folder = tmp_path / "fern"
    folder.mkdir()
    (folder / "config.yaml").write_text(FERN, encoding="utf-8")
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        fern = await engine.add_creature(str(folder), llm=ScriptedLLM(["Yes."] * 5))
        for name in ("look", "feed"):
            added = TimerTrigger(interval=4 * HOURS, prompt=name)
            await fern.agent.add_trigger(added, trigger_id=name)
        names = {name: name for name in _due(fern)}
        water = next(name for name in names if "water" in name)
        greet = next(name for name in names if "greet" in name)
        await wait_until(lambda: _due(fern)[greet] > 1, what="the turn it asked for")
    [file] = (tmp_path / "sessions").glob("*.kohakutr")

    # Three hours later; the time of one of them came meanwhile, more than once.
    store = SessionStore(file)
    ends = store.load_timer_ends("fern")
    assert ends.keys() >= {water, greet, "look", "feed"}
    assert all(abs(at - time.time() - 4 * HOURS) < 60 for at in ends.values())
    ends = {name: at - 3 * HOURS for name, at in ends.items()}
    store.save_state("fern", timer_ends={**ends, "feed": time.time() - 9 * HOURS})
    store.close()

    engine = await Terrarium.resume(file, llm=ScriptedLLM(["Yes."] * 5))
    async with engine:
        [fern] = engine.list_creatures()
        due = _due(fern)
    assert 0.9 < due[water] < 1.1 and 0.9 < due["look"] < 1.1
    assert due["feed"] < 0.01
    assert 0.9 < due[greet] < 1.1


class _Held(ScriptedLLM):
    """A model that is asked and does not answer any more."""

    async def chat(self, messages, **options):
        self.call_log.append(messages)
        await asyncio.Event().wait()
        yield ""


@pytest.mark.parametrize("which", ["greet", "water"])
async def test_the_next_interval_of_a_timer_is_kept_from_the_moment_its_turn_begins(
    tmp_path, monkeypatch, which
):
    """Fault: while its turn ran, the session had no next time of a timer, or the one that
    was over. When KT ended then, it began anew or woke the creature for the same again.
    """
    monkeypatch.setattr(timer, "OVERDUE_SECONDS", 0.0)
    folder = tmp_path / "fern"
    folder.mkdir()
    (folder / "config.yaml").write_text(FERN, encoding="utf-8")
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        await engine.add_creature(str(folder), llm=ScriptedLLM(["Yes."] * 5))
    [file] = (tmp_path / "sessions").glob("*.kohakutr")
    over = time.time()
    store = SessionStore(file)
    # Without a time ``greet`` fires at once.
    ends = {"water": over + 3 * HOURS}
    if which == "water":
        ends = {"water": over, "greet": over + 3 * HOURS}
    store.save_state("fern", timer_ends=ends)
    store.close()

    llm = _Held()
    async with await Terrarium.resume(file, llm=llm) as engine:
        await wait_until(lambda: llm.call_log, what="its turn")
        [fern] = engine.list_creatures()
        # What a KT that is killed now leaves behind.
        kept = fern.agent.session_store.load_timer_ends("fern")
        assert 3.9 < (kept[which] - over) / HOURS < 4.1
        assert 3.9 < _due(fern)[which] < 4.1
