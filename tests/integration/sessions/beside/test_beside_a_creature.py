"""Journey: a plugin runs an agent of its own beside a creature.

What that agent was shown, thought, called and answered is in the session, and the creature
notices nothing of it: not in its history, its requests or its context. The computer dies,
the session goes on, and the agent that the plugin makes then has a record of its own after
the first. What both used is counted once. A branch takes along what was done up to it;
whoever is given the session does not get it, and nobody finds it as words of the creature.
"""

import shutil
from contextlib import closing
from pathlib import Path

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.function import tool
from kohakuterrarium.session.run_sync.leave_out import copy_for_others
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.rebuild import rebuild_history_index
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.views import read_view
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

CREATURE = """\
name: ann
system_prompt: You know the sea.
plugins:
  - name: watch
    type: custom
    module: ./watch.py
    class: Watch
"""
PLUGIN = """\
from kohakuterrarium.modules.plugin.base import BasePlugin

class Watch(BasePlugin):
    name = "watch"

    async def on_load(self, context):
        self.context = context
"""
USED = {"prompt_tokens": 50, "completion_tokens": 5, "total_tokens": 55}


def used(text="", **more) -> ScriptEntry:
    return ScriptEntry(text, usage=USED, **more)


@tool
def jot(text: str) -> str:
    """Write a line down."""
    return f"JOTTED {text}"


def plugin_of(creature):
    return creature.agent.plugins.get_plugin("watch")


async def an_agent_beside(creature, script):
    """What the plugin makes, as a plugin does it."""
    agent = await plugin_of(creature).context.build_agent(
        AgentConfig(name="w", system_prompt="WATCH the shore.", tool_format="native"),
        role="watcher",
        llm=ScriptedLLM(script),
        tools=[jot],
        io="headless",
    )
    await agent.start()
    return agent


def runs(path, name="tree") -> list[dict]:
    nodes = read_view(Path(path), name, {})["nodes"]
    return [node for node in nodes if node.get("plugin")]


def recorded(path, agent) -> list[dict]:
    args = {"agent": agent, "turn_index": None, "types": None}
    args |= {"from_ts": None, "to_ts": None, "limit": 200, "cursor": None}
    return read_view(Path(path), "events", args)["events"]


async def test_an_agent_that_a_plugin_runs_is_in_the_session(tmp_path, monkeypatch):
    models = []

    def model(_config, llm=None):
        models.append(ScriptedLLM([used("High water is at six."), used("At noon.")]))
        return models[-1]

    monkeypatch.setattr(agent_init, "create_llm_provider", model)
    folder = tmp_path / "ann"
    folder.mkdir()
    (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
    (folder / "watch.py").write_text(PLUGIN, encoding="utf-8")
    sessions, after = tmp_path / "sessions", tmp_path / "after"

    async with Terrarium(session_dir=str(sessions)) as engine:
        ann = await engine.add_creature(str(folder), pwd=str(tmp_path))
        store = ann.agent.session_store
        await ann.agent.inject_input("When is the tide?", source="web")
        own = store.get_events("ann")
        jotted = used(calls=[("jot", {"text": "gulls"})])
        beside = await an_agent_beside(ann, [jotted, used("Noted."), used("Quiet.")])
        await beside.run("A PELICAN landed")
        await beside.run("It left")
        assert [e["type"] for e in store.get_events("ann")[len(own) :]] == [
            "subagent_token_usage"
        ] * 2, "only what it used is told to the creature's log"
        store.flush()
        ignore = shutil.ignore_patterns("*.lock")
        shutil.copytree(sessions, after, ignore=ignore)
        await beside.stop()

    (path,) = after.glob("*.kohakutr")
    (first,) = runs(path)
    assert (first["host"], first["plugin"], first["role"]) == (
        "ann",
        "watch",
        "watcher",
    )
    events = recorded(path, first["id"])
    assert events[0]["system_prompt"].startswith("WATCH the shore.")
    said = [e["content"] for e in events if e["type"] == "user_message"]
    assert said == ["A PELICAN landed", "It left"]
    (result,) = [e for e in events if e["type"] == "tool_result"]
    assert (result["name"], result["output"]) == ("jot", "JOTTED gulls")

    async with Terrarium(session_dir=str(after)) as engine:
        await engine.adopt_session(path)
        (ann,) = engine.list_creatures()
        store = ann.agent.session_store
        told = await plugin_of(ann).context.conversation()
        assert [one.text for one in told] == [
            "When is the tide?",
            "High water is at six.",
        ]
        await ann.agent.inject_input("And the next?", source="web")
        assert "PELICAN" not in str(models[-1].call_log)
        beside = await an_agent_beside(ann, [used("Still quiet.")])
        await beside.run("A second WALRUS")
        await beside.stop()
        # Two requests of the creature, four beside it.
        totals = store.token_usage("ann", include_subagents=True, include_attached=True)
        assert totals["total_tokens"] == 2 * 55
        beside_it = [one["total_tokens"] for one in totals["subagents"].values()]
        assert (sum(beside_it), totals["attached"]) == (4 * 55, {})
        path = Path(store.path)

    whole = read_view(path, "summary", {"agent": None})
    assert whole["agents"] == ["ann"]
    assert whole["totals"]["tokens"]["prompt"] == 6 * 50
    assert [run["id"] for run in runs(path)][0] == first["id"]
    second = runs(path)[1]
    assert recorded(path, first["id"]) == events, "the first record stays as it was"
    assert "WALRUS" in str(recorded(path, second["id"]))

    with closing(SessionStore(str(path))) as store:
        cut = max(e["event_id"] for e in events)
        with closing(store.fork(str(tmp_path / "cut.kohakutr"), at_event_id=cut)) as at:
            kept = [one["namespace"] for one in at.discover_attached_agents()]
            assert kept == [first["id"]]

    given = copy_for_others(path)
    assert not runs(given)
    for word in (b"PELICAN", b"WALRUS", b"gulls"):
        assert word not in given.read_bytes()
    assert b"High water" in given.read_bytes()

    rebuild_history_index(path, vectors="drop")
    with closing(SessionStore(str(path))) as store:
        with closing(history_beside(str(path), store)) as index:
            assert index.search("water", mode="fts")
            assert not index.search("PELICAN", mode="fts")
