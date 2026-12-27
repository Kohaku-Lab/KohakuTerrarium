"""A computer that stops while a team is divided: every creature can be opened again."""

import shutil

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.channels.lifecycle import unwire_creature
from kohakuterrarium.terrarium.graph import checkpoint
from kohakuterrarium.testing.llm import ScriptedLLM

# SQLite makes the shared memory of a file anew; a lock ends with its process.
NOT_LEFT = shutil.ignore_patterns("*-shm", "*lock", "*.drives*")


async def _found_in(folder) -> set[str]:
    """The creatures of all sessions of ``folder`` that can be opened."""
    found = set()
    for file in sorted(folder.glob("*.kohakutr")):
        try:
            path = resolve_resume_path(str(file))
            engine = await Terrarium.resume(str(path), llm=ScriptedLLM(["yes"]))
        except (SessionNotResumableError, ValueError):
            continue
        async with engine:
            found |= {one.name for one in engine.list_creatures()}
    return found


async def _team(engine, *names):
    """Creatures in one graph, each of which hears the one before it."""
    graph_id = None
    for name in names:
        made = await engine.add_creature(
            AgentConfig(name=name, system_prompt="Answer."),
            creature_id=name,
            graph=graph_id,
            llm=ScriptedLLM(["yes"]),
            io="headless",
        )
        graph_id = made.graph_id
    for one, other in zip(names, names[1:]):
        await engine.connect(one, other, channel=f"to-{other}")


@pytest.mark.parametrize("was_joined", [False, True])
@pytest.mark.parametrize("how", ["disconnect", "unwire", "channel", "remove"])
async def test_no_creature_is_without_a_session(tmp_path, monkeypatch, how, was_joined):
    folder, team = tmp_path / "sessions", {"ann", "bob", "cid", "dan"}
    cuts, save = [], checkpoint.checkpoint

    async def saved(engine, graph_id):
        done = await save(engine, graph_id)
        # The log of the file is not moved during the copy.
        await engine._session_stores[graph_id].run(lambda: None)
        cuts.append(tmp_path / f"cut-{len(cuts)}")
        shutil.copytree(folder, cuts[-1], ignore=NOT_LEFT)
        return done

    async with Terrarium(session_dir=folder) as engine:
        if was_joined:
            # The team goes on in the file of its graph, also after it is divided.
            await _team(engine, "ann", "bob", "cid")
            await _team(engine, "dan")
            await engine.connect("cid", "dan", channel="to-dan")
        else:
            await _team(engine, "ann", "bob", "cid", "dan")
        with monkeypatch.context() as patch:
            patch.setattr(checkpoint, "checkpoint", saved)
            match how:
                case "disconnect":
                    await engine.disconnect("cid", "dan", channel="to-dan")
                case "unwire":
                    await unwire_creature(engine, "dan", "to-dan", "listen")
                case "channel":
                    graph_id = engine.get_creature("cid").graph_id
                    await engine.remove_channel(graph_id, "to-dan")
                case "remove":
                    await engine.remove_creature("cid")
                    team.discard("cid")
        assert len(engine.list_graphs()) == 2
    assert len(cuts) > 1
    for cut in cuts:
        # The files name each other by where they are.
        shutil.rmtree(folder)
        cut.rename(folder)
        assert team <= await _found_in(folder), cut.name
