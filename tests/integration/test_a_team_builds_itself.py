"""A creature shares out its work: it spawns members, hears of each, and lets them go."""

import pytest

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.studio.persistence.viewer.summary import build_subagent_usage
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_whole_run,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)

USED = {"prompt_tokens": 100, "completion_tokens": 10}

CONFIG = """\
name: {name}
llm: test/scripted
model: scripted-model
provider: test
system_prompt: You help.
tool_format: native
input: {{type: none}}
output: {{type: stdout}}
"""


def call(tool, **args):
    return ScriptEntry(calls=[(tool, args)], usage=USED)


def spawn(root, name):
    """The call that starts the member ``name``, whose folder is in ``root``."""
    path = (root / name).as_posix()
    return "group_add_node", {"config_path": path, "name": name, "task": f"do {name}"}


# What each member does with its first task.
MEMBERS = {
    "writes": [
        call("group_send", to="lead", message="RESULT of writes"),
        ScriptEntry("told it", usage=USED),
    ],
    "forgets": [ScriptEntry("my findings, for nobody", usage=USED)],
    "breaks": [ScriptEntry("never said")],
    # Its own member forgets too: it is at work until it has heard of that.
    "leads": [
        ScriptEntry("SPAWNS", usage=USED),
        ScriptEntry("I wait", usage=USED),
        call("group_send", to="lead", message="RESULT of leads"),
        ScriptEntry("told it", usage=USED),
    ],
    "below": [ScriptEntry("text of below", usage=USED)],
    "wired": [ScriptEntry("said to the user"), ScriptEntry("said by wire")],
    # Waits for its own member, whose first answer never comes to its end.
    "middle": [
        ScriptEntry("SPAWNS"),
        ScriptEntry("I wait"),
        call("group_send", to="lead", message="RESULT of middle"),
        ScriptEntry("told it"),
    ],
    "stuck": [ScriptEntry("half", delay_per_chunk=600), ScriptEntry("found it")],
    "lead": [],
}
DIRECT = ("writes", "forgets", "breaks", "leads")


class Broken(ScriptedLLM):
    async def chat(self, messages, **kwargs):
        raise ValueError("no such model")
        yield


@pytest.fixture
def models(monkeypatch, tmp_path):
    for name in MEMBERS:
        (tmp_path / name).mkdir()
        text = CONFIG.format(name=name)
        (tmp_path / name / "config.yaml").write_text(text, encoding="utf-8")
    built = {}
    scripts = {name: list(script) for name, script in MEMBERS.items()}
    scripts["middle"][0] = ScriptEntry(calls=[spawn(tmp_path, "stuck")])
    scripts["leads"][0] = ScriptEntry(calls=[spawn(tmp_path, "below")], usage=USED)

    def create(config, llm=None):
        kind = Broken if config.name == "breaks" else ScriptedLLM
        return built.setdefault(config.name, kind(scripts[config.name]))

    monkeypatch.setattr(bootstrap_llm, "create_llm_provider", create)
    monkeypatch.setattr(agent_init, "create_llm_provider", create)
    return built


def read_by(llm) -> str:
    """All that the creature of a model was sent beside its own words."""
    asked = llm.call_log[-1] if llm.call_log else []
    return "\n".join(str(m["content"]) for m in asked if m["role"] == "user")


def lead_config(folder):
    return AgentConfig(
        name="lead",
        system_prompt="You lead.",
        tool_format="native",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
    )


async def test_a_lead_hears_of_every_member_and_lets_them_go(models, tmp_path):
    spawns = [spawn(tmp_path, name) for name in DIRECT]
    script = [ScriptEntry(calls=spawns, usage=USED), ScriptEntry("I wait", usage=USED)]
    model = ScriptedLLM(script)
    config = lead_config(tmp_path)
    async with Terrarium(
        pwd=str(tmp_path), session_dir=tmp_path / "sessions"
    ) as engine:
        lead = await engine.add_creature(config, llm=model, is_privileged=True)
        await lead.run("too much for one")

        told = ("of writes", "findings, for nobody", "from breaks]", "of leads")
        await wait_until(
            lambda: all(text in read_by(model) for text in told),
            what="a word of every member",
            timeout=30,
        )
        await wait_until(lambda: lead.status == "idle", what="the lead to rest")
        heard = read_by(model)
        # Who wrote itself is not announced beside its message.
        assert heard.count("RESULT of writes") == 1
        assert "told it" not in heard and "text of below" not in heard
        assert "text of below" in read_by(models["leads"])

        members = {one.name: one for one in engine.list_creatures()}
        assert set(members) == {"lead", "below", *DIRECT}
        # A member without a channel knows who it works for.
        await engine._runtime_prompt.refresh_creature(members["writes"])
        prompt = members["writes"].agent.get_system_prompt()
        assert "`lead`" in prompt and "`group_send`" in prompt

        for name in ("below", *DIRECT):
            await engine.remove_creature(members[name], split=False)
        store = lead.agent.session_store
        said = build_subagent_usage(store, "s")
        assert said["present"] == ["lead"]
        left = {one["name"]: one["tokens"] for one in said["left"]}
        assert set(left) == {"below", *DIRECT}
        assert left["writes"] == {"prompt": 200, "completion": 20, "cached": 0}
        assert left["below"] == {"prompt": 100, "completion": 10, "cached": 0}


async def test_what_the_user_or_a_wire_brings_is_not_told_again(models, tmp_path):
    order = call("group_send", to="wired", message="now for me")
    model = ScriptedLLM([order, ScriptEntry("ok")])
    async with Terrarium(pwd=str(tmp_path)) as engine:
        lead = await engine.add_creature(
            AgentConfig(name="lead", tool_format="native", agent_path=tmp_path),
            llm=model,
            is_privileged=True,
            io="headless",
        )
        wired = await engine.add_creature(
            str(tmp_path / "wired"),
            graph=lead.graph_id,
            creature_id="wired",
            parent_creature_id=lead.creature_id,
        )
        await wired.run("the user asks")
        assert model.call_log == []
        await engine.wire_output("wired", {"to": "lead", "with_content": True})
        await lead.run("ask it")
        await wait_until(lambda: "said by wire" in read_by(model), what="the wire")
        await wait_until(lambda: lead.status == "idle", what="the lead to rest")
        assert read_by(model).count("said by wire") == 1
        assert "said to the user" not in read_by(model)


async def test_a_first_task_that_a_restart_cut_off_is_told_once(
    models, tmp_path, monkeypatch
):
    monkeypatch.setattr(run_state, "BOOT_ID", run_state.BOOT_ID)
    sessions = tmp_path / "sessions"
    script = [ScriptEntry(calls=[spawn(tmp_path, "middle")]), *map(ScriptEntry, "abc")]
    models["lead"] = model = ScriptedLLM(script)

    def team(engine):
        return {one.name: one for one in engine.list_creatures()}

    def asked():
        return [len(models[name].call_log) for name in ("lead", "middle", "stuck")]

    async def restart(engine):
        (store,) = engine._session_stores.values()
        run_state.mark_shutdown(store)
        await engine.shutdown()
        run_state.BOOT_ID = run_state.new_node_boot()
        left = read_whole_run(store.path)
        engine = Terrarium(session_dir=sessions)
        graph_id = await engine.adopt_session(store.path)
        run_state.thaw(engine._session_stores[graph_id])
        run_state.set_lifecycle(engine._session_stores[graph_id], live=True)
        await apply_run_classes(engine, graph_id, **left, nudge=False)
        return engine

    engine = Terrarium(pwd=str(tmp_path), session_dir=sessions)
    try:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True
        )
        await lead.run("too much for one")
        await wait_until(
            lambda: "stuck" in models and asked() == [2, 2, 1], what="the first tasks"
        )
        await wait_until(lambda: team(engine)["middle"].status == "idle", what="middle")

        # The second one comes before anybody has read of the first.
        ran = run_state.BOOT_ID
        engine = await restart(await restart(engine))
        members = team(engine)
        assert members["stuck"].turn_status()["cut_off"]
        assert members["stuck"].turn_status()["restart"]["id"] == ran

        await members["lead"].run("How far are they?")
        assert asked() == [3, 2, 1], "the user alone started a turn"
        assert read_by(model).count("before middle, a creature of yours") == 1
        assert "stuck" not in read_by(model)

        members["stuck"].go_on()
        await wait_until(
            lambda: "RESULT of middle" in read_by(model), what="the end of the work"
        )
        heard = read_by(models["middle"])
        assert heard.count("before stuck, a creature of yours") == 1
        assert "found it" in heard
    finally:
        await engine.shutdown()
