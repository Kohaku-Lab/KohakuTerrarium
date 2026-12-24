"""The notes of a graph through merge, split, resume and changes by everybody."""

import asyncio
import re
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.core.memory.model import USER
from kohakuterrarium.core.memory.render import PLAIN
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.terrarium.creature.memory import agent_change_memory
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptEntry
from tests.helpers.waiting import wait_until

NEWS = "[Your team's notes changed: "
_OF_THE_PROMPT = re.compile(
    r"\[Your system prompt changed.*?\[End of the change to your system prompt\]\s*",
    re.DOTALL,
)


def _call(content: str = "", **args: str) -> str:
    lines = "".join(f"@@{key}={value}\n" for key, value in args.items())
    return f"[/memory]\n{lines}{content}\n[memory/]"


def _say(creature: Any, *answers: str) -> None:
    llm = creature.agent.llm
    llm.script = [ScriptEntry("ok")] * llm.call_count + [
        ScriptEntry(answer) for answer in answers
    ]


async def _do(creature: Any, *answers: str, text: str = "go") -> str:
    """Run one turn with these answers; returns the message the last one answers.

    What it says of the group itself is left out.
    """
    _say(creature, *answers, "ok")
    assert (await creature.run(text, timeout=10)).ok
    heard = str(creature.agent.llm.last_messages[-1]["content"])
    return _OF_THE_PROMPT.sub("", heard)


def _team(creature: Any) -> dict[str, str]:
    current = creature.agent.team_notes.current()
    return {name: note.text for name, note in current.items()}


def _saved(creature: Any) -> dict[str, str]:
    """The team notes in the session file of the creature's graph."""
    rows = read_prefix(creature.agent.session_store.state, ROW_PREFIX)
    return {row["note"]: row["text"] for _, row in rows}


def _places(creature: Any) -> list[str]:
    """Where the model may put a note, as its request offers it."""
    schemas = creature.agent.controller._get_native_tool_schemas()
    (memory,) = [schema for schema in schemas if schema.name == "memory"]
    return memory.parameters["properties"]["where"]["enum"]


async def exercise_team_notes(folder: Path) -> None:
    folder.mkdir(parents=True)
    config = folder / "config.yaml"
    config.write_text(
        "name: worker\ntool_format: bracket\nsystem_prompt: You work.\ntools: []\n"
        "input: {type: none}\noutput: {type: none}\n",
        encoding="utf-8",
    )

    async def add(engine: Terrarium, name: str) -> Any:
        return await engine.add_creature(
            str(config), name=name, pwd=folder, creature_id=name
        )

    async with Terrarium(session_dir=folder / "sessions") as engine:
        ada, bob, eve = [await add(engine, name) for name in ("ada", "bob", "eve")]
        # Alone nobody is offered a team; a note put there anyway is not lost.
        assert _places(ada) == ["session", "kept"]
        await _do(ada, _call(action="write", name="api", content="A", where="team"))
        await _do(ada, _call(action="write", name="mine", content="PRIVATE"))
        await _do(bob, _call(action="write", name="api", content="B", where="team"))
        assert _saved(ada) == {"api": "A"} and _saved(bob) == {"api": "B"}

        # Two graphs become one: nothing is lost, who wrote the later note is told.
        await engine.connect(ada, bob, channel="work")
        both = {"api": "A", "api-2": "B"}
        assert _team(ada) == _team(bob) == _saved(ada) == _saved(bob) == both
        assert _places(ada) == _places(bob) == ["session", "team", "kept"]
        said = await _do(bob, text="and now")
        assert said.startswith(f"{NEWS}'api' written by ada, 'api-2' (was 'api').")
        assert said.endswith("and now") and await _do(bob, text="x") == "x"
        assert f"{NEWS}'api-2' written by bob." in await _do(ada)

        # A change is named, not shown, and wakes nobody.
        calls = ada.agent.llm.call_count
        read = _call(action="read", name="api")
        edit = _call(action="edit", name="api", old="A", content="AA")
        await _do(bob, read, edit)
        assert _team(ada)["api"] == "AA" and ada.agent.llm.call_count == calls
        # Who has not seen it does not write over it, and then may.
        write = _call(action="write", name="api", content="ADA")
        said = await _do(ada, write)
        assert "Not saved: bob changed team note 'api'" in said and "AA" in said
        assert _team(bob)["api"] == "AA"
        await _do(ada, write)
        assert _team(bob)["api"] == "ADA"
        assert "PRIVATE" not in await _do(bob, _call(action="read"))
        assert "mine" not in str(bob.agent.llm.last_messages)

        # The user shares a note of a creature: it hears of the move alone.
        own = notes_of(ada.agent).get("mine")
        await agent_change_memory(ada.agent, "mine", own.text, own.id, "team")
        said = await _do(ada)
        assert "Of 'mine' there is now only the team note, which your team has" in said
        assert NEWS not in said
        assert f"{NEWS}'mine' written by the user." in await _do(bob)
        events = ada.agent.session_store.get_events("ada")
        places = [e["where"] for e in events if e["type"] == "memory_changed"]
        assert places == ["team", "session", "team", "team", "session"]

        # Who joins later gets the notes; then the graph splits.
        await engine.connect(bob, eve, channel="late")
        said = await _do(eve)
        assert said.startswith(PLAIN) and "## api (shared with your team" in said
        assert _team(eve) == {"api": "ADA", "api-2": "B", "mine": "PRIVATE"}
        await engine.disconnect(ada, bob, channel="work")
        assert ada.graph_id != bob.graph_id
        gone = _call(action="delete", name="mine")
        await _do(bob, gone)
        assert "mine" in _team(bob), "seen by name only: shown before it goes"
        await _do(bob, gone)
        assert "mine" not in _team(eve) and _team(ada)["mine"] == "PRIVATE"
        assert _saved(eve)["mine"] is None and _saved(ada)["mine"] == "PRIVATE"
        assert f"{NEWS}'mine' deleted by bob." in await _do(eve)
        assert await _do(eve, text="y") == "y"
        await _do(ada, _call(action="write", name="api", content="ADA-2"))

        # Together again, the deletion and the newer text hold.
        await engine.connect(ada, eve, channel="again")
        assert _team(ada) == _team(bob) == {"api": "ADA-2", "api-2": "B"}
        assert f"{NEWS}'mine' deleted by bob." in await _do(ada)
        path = Path(ada.agent.session_store.path)

    async with await Terrarium.resume(str(path)) as engine:
        back = {creature.name: creature for creature in engine.list_creatures()}
        assert set(back) == {"ada", "bob", "eve"}
        for creature in back.values():
            assert _team(creature) == {"api": "ADA-2", "api-2": "B"}
        await agent_change_memory(back["bob"].agent, "api", None, where="team")
        assert _saved(back["ada"])["api"] is None
        note = back["ada"].agent.team_notes.board.newest("api")
        assert (note.text, note.by) == (None, USER)


async def _later() -> None:
    """Wait until a note gets another time than one written before."""
    now = round(time.time(), 3)
    await wait_until(lambda: round(time.time(), 3) > now, interval=0.001)


async def exercise_team_on_two_machines(cluster: Any, configs: list[Any]) -> None:
    """The same notes on both workers, also after one was away; apart, each its own."""
    service, here, there = cluster.service, *cluster.workers.values()
    pair = []
    for config, (_, engine, _), node in zip(configs, (here, there), cluster.workers):
        info = await service.add_creature(config, on_node=node)
        pair.append(engine.get_creature(info.creature_id))
    ada, bob = pair
    await agent_change_memory(ada.agent, "api", "A", where="team")
    await _later()
    await agent_change_memory(bob.agent, "api", "B", where="team")
    assert not ada.agent.team_notes.shared()
    assert PLAIN in await _do(ada) and PLAIN in await _do(bob)

    async def same(**notes: str) -> None:
        try:
            await asyncio.wait_for(
                wait_until(lambda: _team(ada) == _team(bob) == notes), 8
            )
        except TimeoutError:
            raise AssertionError((_team(ada), _team(bob), notes)) from None

    await service.connect(ada.creature_id, bob.creature_id, channel="far")
    await same(**{"api": "A", "api-2": "B"})
    assert _places(ada) == _places(bob) == ["session", "team", "kept"]
    assert f"{NEWS}'api' written by the user" in await _do(bob)
    write = _call("C", action="write", name="plan", where="team")
    await _do(bob, write)
    await same(**{"api": "A", "api-2": "B", "plan": "C"})
    assert f"'plan' written by {bob.name}" in await _do(ada)
    assert _saved(ada) == _saved(bob)

    # Away, each goes on with what it has; back, nothing is lost.
    node = list(cluster.workers)[1]
    await cluster.host._clients[node].connection.close()
    await wait_until(lambda: node not in cluster.host._clients)
    service.drop_remote(node)
    await agent_change_memory(ada.agent, "plan", "C-HERE", where="team")
    await _later()
    await agent_change_memory(bob.agent, "plan", "C-THERE", where="team")
    await agent_change_memory(bob.agent, "api-2", None, where="team")
    await wait_until(lambda: node in cluster.host._clients)
    service.add_remote(node)
    await same(**{"api": "A", "plan": "C-HERE", "plan-2": "C-THERE"})

    await service.disconnect(ada.creature_id, bob.creature_id, channel="far")
    await agent_change_memory(ada.agent, "plan", None, where="team")
    await asyncio.sleep(0.1)
    assert "plan" in _team(bob) and "plan" not in _team(ada)
