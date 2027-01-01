"""A creature shares out its work: it spawns members, hears of each, and lets them go."""

import asyncio

import pytest

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.studio.persistence.viewer.summary import build_subagent_usage
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_whole_run,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.guest.seat import take_seat
from kohakuterrarium.terrarium.guest.talk import send
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.task.order import Order
from kohakuterrarium.terrarium.task.work import Work
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import finish_within, wait_until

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


def spawn(root, name, *channels):
    """The call that starts the member ``name``, whose folder is in ``root``."""
    path = (root / name).as_posix()
    args = {"config_path": path, "name": name, "task": f"do {name}"}
    return "group_add_node", args | ({"channels": list(channels)} if channels else {})


def on(words, tool, **args):
    """What a creature calls when it reads ``words``."""
    return ScriptEntry(match=words, calls=[(tool, args)], usage=USED)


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
    "slow": [
        call("group_send", to="lead", message="RESULT of slow"),
        ScriptEntry("told it"),
    ],
    "silent": [ScriptEntry("text of silent")],
    # Takes in a member of its own when the others have ended their turns.
    "hires": [
        ScriptEntry("SPAWNS"),
        ScriptEntry("I wait"),
        call("group_send", to="lead", message="RESULT of hires"),
        ScriptEntry("told it"),
    ],
    "lead": [],
}
# Those that work until the test lets them go.
HELD = ("slow", "silent")
DIRECT = ("writes", "forgets", "breaks", "leads")

# Members whose parts touch: what each does with what it reads, then its last text.
TALKING = {
    "keeps": [
        on("which format", "send_channel", channel="parts", message="JSON LINES"),
        on("do keeps", "group_send", to="lead", message="RESULT of keeps"),
        ScriptEntry("told both"),
    ],
    "asks": [
        on("do asks", "send_channel", channel="parts", message="which format?"),
        on("JSON LINES", "group_send", to="lead", message="RESULT of asks"),
        ScriptEntry("asks waits for keeps"),
    ],
    "right": [ScriptEntry("right did not care")],
    "left": [
        on("do left", "send_channel", channel="pair", message="anybody there?"),
        ScriptEntry("left got no answer"),
    ],
    "reports": [
        on("do reports", "send_channel", channel="news", message="may I start?"),
        on("START NOW", "group_status"),
        ScriptEntry("the end of reports"),
    ],
    # Its own member answers it on a channel, and then it ends without a word itself.
    "between": [
        ScriptEntry("SPAWNS", match="do between"),
        ScriptEntry("the end of between"),
    ],
    "speaks": [
        on("do speaks", "send_channel", channel="low", message="RESULT of speaks"),
        ScriptEntry("said it"),
    ],
}


class Reader(ScriptedLLM):
    """Finds its cue in every message, also when several arrive together."""

    @staticmethod
    def _last_user(messages):
        return read(messages)


class Held(ScriptedLLM):
    def __init__(self, script):
        super().__init__(script)
        self.free = asyncio.Event()

    async def chat(self, messages, **kwargs):
        await self.free.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


class HeldAtTheEnd(Reader):
    """Answers once, and goes on when the test lets it."""

    def __init__(self, script):
        super().__init__(script)
        self.free = asyncio.Event()

    async def chat(self, messages, **kwargs):
        if self.call_log:
            await self.free.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


class Broken(ScriptedLLM):
    async def chat(self, messages, **kwargs):
        raise ValueError("no such model")
        yield


@pytest.fixture
def models(monkeypatch, tmp_path):
    for name in (*MEMBERS, *TALKING):
        (tmp_path / name).mkdir()
        text = CONFIG.format(name=name)
        (tmp_path / name / "config.yaml").write_text(text, encoding="utf-8")
    built = {}
    scripts = {name: list(script) for name, script in (MEMBERS | TALKING).items()}
    scripts["middle"][0] = ScriptEntry(calls=[spawn(tmp_path, "stuck")])
    scripts["hires"][0] = ScriptEntry(calls=[spawn(tmp_path, "silent")])
    scripts["leads"][0] = ScriptEntry(calls=[spawn(tmp_path, "below")], usage=USED)
    low = ("group_channel", {"action": "create", "channel": "low"})
    scripts["between"][0] = ScriptEntry(
        match="do between", calls=[low, spawn(tmp_path, "speaks", "low")], usage=USED
    )

    def create(config, llm=None):
        kind = Reader if config.name in TALKING else ScriptedLLM
        kind = Broken if config.name == "breaks" else kind
        kind = Held if config.name in (*HELD, "hires") else kind
        kind = HeldAtTheEnd if config.name == "speaks" else kind
        return built.setdefault(config.name, kind(scripts[config.name]))

    monkeypatch.setattr(bootstrap_llm, "create_llm_provider", create)
    monkeypatch.setattr(agent_init, "create_llm_provider", create)
    return built


def read(messages) -> str:
    return "\n".join(str(m["content"]) for m in messages if m["role"] == "user")


def read_by(llm) -> str:
    """All that the creature of a model was sent beside its own words."""
    return read(llm.call_log[-1] if llm and llm.call_log else [])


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


async def test_a_team_grows_past_the_size_its_recipe_plans(models, tmp_path):
    """Faults: the planned size refuses what nobody can allow, in a resumed session too;
    the team is not told how far it has grown."""
    recipe = tmp_path / "terrarium.yaml"
    recipe.write_text(
        "terrarium:\n  name: shop\n  max_creatures: 2\n"
        "  creatures:\n"
        "    - {name: lead, base_config: ./lead, privileged: true}\n"
        "    - {name: right, base_config: ./right}\n",
        encoding="utf-8",
    )
    grow = [ScriptEntry(calls=[spawn(tmp_path, "writes")])]
    look = [call("group_status"), ScriptEntry("seen")]
    models["lead"] = ScriptedLLM([*grow, *look, *[ScriptEntry("I wait")] * 3])

    def told(llm) -> list[str]:
        return [str(m["content"]) for m in llm.call_log[-1] if m["role"] == "tool"]

    sessions = tmp_path / "sessions"
    async with Terrarium(pwd=str(tmp_path), session_dir=sessions) as engine:
        await engine.apply_recipe(str(recipe))
        lead = next(one for one in engine.list_creatures() if one.is_privileged)
        await lead.run("more than two can do")
        added, status = told(models["lead"])[:2]
        assert "The group has 3 creatures now; its recipe plans for 2." in added
        assert "The recipe plans for 2 creatures; there are 3." in status
        await wait_until(lambda: lead.status == "idle", what="the lead to rest")

    (path,) = sessions.glob("*.kohakutr")
    again = [
        ScriptEntry(calls=[spawn(tmp_path, "forgets")]),
        *[ScriptEntry("I wait")] * 3,
    ]
    models["lead"] = ScriptedLLM(again)
    async with Terrarium(pwd=str(tmp_path), session_dir=sessions) as engine:
        await engine.adopt_session(path)
        lead = next(one for one in engine.list_creatures() if one.is_privileged)
        await lead.run("one more")
        assert "The group has 4 creatures now; its recipe plans for 2." in (
            told(models["lead"])[-1]
        )


async def test_a_task_is_done_when_a_member_that_came_later_is(models, tmp_path):
    """Fault: whoever joins while the task waits for the others is not waited for, and
    ends in the middle of its work with the process of the task."""
    script = [
        ScriptEntry(calls=[spawn(tmp_path, "hires")]),
        "I wait",
        "It is all here.",
    ]
    async with Terrarium(pwd=str(tmp_path)) as engine:
        lead = await engine.add_creature(
            lead_config(tmp_path),
            llm=ScriptedLLM(script),
            is_privileged=True,
            io="headless",
        )
        work = Work(lead, engine.list_creatures, Order("go"), lambda _news: None)
        task = asyncio.create_task(work.done())
        await wait_until(
            lambda: "hires" in models and lead.status == "idle", what="the wait"
        )
        models["hires"].free.set()
        await wait_until(
            lambda: "silent" in models and team(engine)["hires"].status == "idle",
            what="the member that came later",
        )
        assert not (await asyncio.wait({task}, timeout=0.5))[0]
        models["silent"].free.set()
        result = await finish_within(task, "the task", 30)
        assert result.ok and result.text.endswith("It is all here.")
        assert "RESULT of hires" in read_by(lead.agent.llm)


async def test_a_lead_names_the_model_of_a_member_from_the_list(models, tmp_path):
    """Faults: it cannot find out what llm takes; a name that means nothing, or a model
    nobody is signed in to, starts a member that never answers."""
    save_backend(LLMBackend("mine", "openai", "http://127.0.0.1:9/v1"))
    levels = {level: {"reasoning_effort": level} for level in ("low", "high")}
    for name in ("quick", "deep"):
        groups = {"reasoning": levels} if name == "deep" else {}
        save_profile(LLMPreset(name, name, "mine", variation_groups=groups))

    def spawn_with(llm):
        tool, args = spawn(tmp_path, "writes")
        return ScriptEntry(calls=[(tool, args | {"llm": llm})])

    asked = ("mine/deap", "mine/deep@reasoning=lots", "deepseek/deepseek-flash")
    listed = "mine/deep@reasoning=high"
    model = ScriptedLLM(
        [
            call("group_status", models="all"),
            *[spawn_with(llm) for llm in asked],
            spawn_with(listed),
            *[ScriptEntry("I wait")] * 3,
        ]
    )
    async with Terrarium(pwd=str(tmp_path)) as engine:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True, io="headless"
        )
        await lead.run("which models are there?")
        told = [str(m["content"]) for m in model.call_log[-1] if m["role"] == "tool"]
        rows = [line for line in told[0].splitlines() if line.startswith("- mine/")]
        assert rows == ["- mine/quick", "- mine/deep [@reasoning=low|high]"]
        assert "deepseek" not in told[0] and "127.0.0.1" not in told[0]
        for said, words in zip(
            told[1:4],
            (
                "Closest: mine/deep.",
                "mine/deep takes reasoning=low|high.",
                "deepseek has no key or sign-in",
            ),
            strict=True,
        ):
            assert words in said and "Nothing was started" in said
        members = team(engine)
        assert set(members) == {"lead", "writes"}
        assert members["writes"].agent.llm_identifier() == listed


async def test_a_goal_waits_for_the_members_that_work(models, tmp_path):
    script = [ScriptEntry(calls=[spawn(tmp_path, name) for name in HELD])]
    model = ScriptedLLM([*script, *[ScriptEntry("I wait")] * 12])
    async with Terrarium(
        pwd=str(tmp_path), session_dir=tmp_path / "sessions"
    ) as engine:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True, io="headless"
        )
        user = ActorRef("user", "anna")
        goal = await engine.drives.manager_for(lead.graph_id).create_drive(
            CreateDriveRequest(
                kind="goal",
                title="the wall",
                spec={"objective": "a wall"},
                scope_type="graph",
                scope_id=lead.graph_id,
                owner=user,
                owner_scope="graph",
                created_by=user,
                assignee_creature_id=lead.creature_id,
            ),
            actor=user,
            graph_id=lead.graph_id,
            is_privileged=True,
        )
        service = LocalTerrariumService(engine)

        async def shown_to_wait_for(*names: str) -> None:
            """The lists of drives come to name these and nobody else."""

            async def comes() -> None:
                shown = None
                while shown != set(names):
                    await asyncio.sleep(0.01)
                    view = await service.get_drive(
                        goal.drive_id, actor=user, is_privileged=True
                    )
                    shown = {one["name"] for one in view.waits_for}

            await finish_within(comes(), f"the goal waiting for {names}", 20)

        await wait_until(
            lambda: models.keys() >= set(HELD) and lead.status == "idle",
            what="both to have their work",
        )
        await shown_to_wait_for(*HELD)
        models["slow"].free.set()
        await wait_until(
            lambda: "RESULT of slow" in read_by(model) and lead.status == "idle",
            what="the word of the first",
        )
        # The other one still works.
        assert read_by(model).count("Goal ID:") == 1
        await shown_to_wait_for("silent")
        models["silent"].free.set()
        await wait_until(
            lambda: read_by(model).count("Goal ID:") > 1, what="the goal to go on"
        )
        assert "text of silent" in read_by(model)


async def test_members_ask_each_other_and_the_lead_hears_the_end_of_each(
    models, tmp_path
):
    # The lead leaves the channels of the others alone and stays on the one it made last.
    channels = [
        ("group_channel", {"action": action, "channel": name})
        for name in ("parts", "pair", "news")
        for action in ("create", "unwire")
    ][:-1]
    spawns = [
        spawn(tmp_path, "keeps", "parts"),
        spawn(tmp_path, "asks", "parts"),
        spawn(tmp_path, "right", "pair"),
        spawn(tmp_path, "left", "pair"),
        spawn(tmp_path, "reports", "news"),
        spawn(tmp_path, "between"),
    ]
    model = Reader(
        [
            ScriptEntry(match="too much", calls=channels + spawns, usage=USED),
            on("may I start?", "group_send", to="reports", message="START NOW"),
            ScriptEntry("I wait", usage=USED),
        ]
    )
    config = AgentConfig(name="lead", tool_format="native", agent_path=tmp_path)
    async with Terrarium(
        pwd=str(tmp_path), session_dir=tmp_path / "sessions"
    ) as engine:
        lead = await engine.add_creature(
            config, llm=model, is_privileged=True, io="headless"
        )
        await lead.run("too much for one")

        def is_over(name: str, word: str) -> bool:
            """Whether ``name`` ended its turn after it had read ``word``."""
            status = {one.name: one.status for one in engine.list_creatures()}
            return word in read_by(models.get(name)) and status[name] == "idle"

        # It has the word of its member, which still writes when it ends itself.
        await wait_until(
            lambda: is_over("between", "RESULT of speaks"), what="the end of between"
        )
        models["speaks"].free.set()
        told = (
            "RESULT of keeps",
            "RESULT of asks",
            "right did not care",
            "left got no answer",
            "the end of reports",
            "the end of between",
        )
        await wait_until(
            lambda: all(text in read_by(model) for text in told),
            what="the end of every member",
            timeout=30,
        )
        await wait_until(
            lambda: all(one.status == "idle" for one in engine.list_creatures()),
            what="the team to rest",
        )
        heard = read_by(model)
        assert [heard.count(text) for text in told] == [1] * len(told)
        # One that waits for another is not done.
        assert "asks waits for keeps" not in heard
        assert "START NOW" in read_by(models["reports"])
        assert "RESULT of speaks" in read_by(models["between"])


async def test_an_outside_agent_on_the_channel_does_not_hide_a_silent_end(
    models, tmp_path
):
    opens = ("group_channel", {"action": "create", "channel": "pair"})
    model = Reader(
        [
            ScriptEntry(match="open it", calls=[opens], usage=USED),
            ScriptEntry(match="now right", calls=[spawn(tmp_path, "right", "pair")]),
            ScriptEntry("fine", usage=USED),
        ]
    )
    async with Terrarium(pwd=str(tmp_path)) as engine:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True, io="headless"
        )
        await lead.run("open it")
        guest = await take_seat(engine, lead.graph_id, guest_id="g", name="outside")
        await send(engine, guest, "#pair", "hello from outside")
        await wait_until(
            lambda: "hello from outside" in read_by(model) and lead.status == "idle",
            what="the word of the guest",
        )
        await lead.run("now right")
        await wait_until(
            lambda: "right did not care" in read_by(model), what="the silent end"
        )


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


def team(engine):
    return {one.name: one for one in engine.list_creatures()}


async def restart(engine, *, by_itself=False):
    """End ``engine`` as KT ends, and bring its one session back in another."""
    (store,) = engine._session_stores.values()
    run_state.mark_shutdown(store)
    await engine.shutdown()
    run_state.BOOT_ID = run_state.new_node_boot()
    left = read_whole_run(store.path)
    engine = Terrarium(session_dir=engine.session_dir)
    graph_id = await engine.adopt_session(store.path)
    run_state.thaw(engine._session_stores[graph_id])
    run_state.set_lifecycle(engine._session_stores[graph_id], live=True)
    await apply_run_classes(engine, graph_id, **left, nudge=by_itself)
    return engine


async def test_a_first_task_that_a_restart_cut_off_is_told_once(
    models, tmp_path, monkeypatch
):
    monkeypatch.setattr(run_state, "BOOT_ID", run_state.BOOT_ID)
    sessions = tmp_path / "sessions"
    script = [ScriptEntry(calls=[spawn(tmp_path, "middle")]), *map(ScriptEntry, "abc")]
    models["lead"] = model = ScriptedLLM(script)

    def asked():
        return [len(models[name].call_log) for name in ("lead", "middle", "stuck")]

    engine = Terrarium(pwd=str(tmp_path), session_dir=sessions)
    try:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True
        )
        # The server notes so of every session it runs.
        run_state.set_lifecycle(*engine._session_stores.values(), live=True)
        await lead.run("too much for one")
        await wait_until(
            lambda: "stuck" in models and asked() == [2, 2, 1], what="the first tasks"
        )
        (store,) = engine._session_stores.values()
        await wait_until(
            lambda: run_state.read_run(store, "middle").get("waits_with"),
            what="middle to wait for its own member",
        )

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


@pytest.mark.parametrize("by_itself", [False, True])
async def test_who_waited_for_a_word_when_kt_restarted_is_told_when_none_comes(
    models, tmp_path, monkeypatch, by_itself
):
    """Fault: nobody knew after the restart that it waited, and its creator never heard."""
    monkeypatch.setattr(run_state, "BOOT_ID", run_state.BOOT_ID)
    models["right"] = other = Reader(
        [ScriptEntry("half", delay_per_chunk=600), ScriptEntry("nothing to say")]
    )
    rooms = [
        ("group_channel", {"action": action, "channel": "pair"})
        for action in ("create", "unwire")
    ]
    members = [spawn(tmp_path, name, "pair") for name in ("right", "left")]
    calls = [*rooms, *members]
    models["lead"] = model = Reader([ScriptEntry(match="too much", calls=calls), "ok"])
    end = "left got no answer"

    def waits():
        found = team(engine)
        record = found.get("left") and run_state.read_run(store, "left")
        rest = record and record["state"] == run_state.IDLE and record.get("waits_with")
        return bool(rest and other.call_log and found["lead"].status == "idle")

    engine = Terrarium(pwd=str(tmp_path), session_dir=tmp_path / "sessions")
    try:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True
        )
        await lead.run("too much for one")
        (store,) = engine._session_stores.values()
        await wait_until(waits, what="left to wait for right")
        asked = len(model.call_log)
        engine = await restart(engine, by_itself=by_itself)
        if not by_itself:
            assert team(engine)["right"].turn_status()["cut_off"]
            assert len(model.call_log) == asked, "the user alone starts a turn"
            team(engine)["right"].go_on()
        await wait_until(lambda: end in read_by(model), what="the end of left")
        await wait_until(lambda: team(engine)["lead"].status == "idle", what="rest")
        assert read_by(model).count(end) == 1
        assert "nothing to say" in read_by(model)
    finally:
        await engine.shutdown()


async def test_who_comes_later_reads_what_was_asked_before(models, tmp_path):
    """Fault: a question asked before the other member existed was never read by it."""
    say = "send_channel"
    questions = [
        (say, {"channel": "pair", "message": text})
        for text in ("ALL: who has the plan?", "@right which port?")
    ]
    models["left"] = Reader(
        [
            ScriptEntry(match="do left", calls=questions),
            on("PORT 8000", "group_send", to="lead", message="RESULT of left"),
            "left waits",
        ]
    )
    models["right"] = right = Reader(
        [on("which port?", say, channel="pair", message="PORT 8000"), "done"]
    )
    rooms = [
        ("group_channel", {"action": action, "channel": "pair"})
        for action in ("create", "unwire")
    ]
    model = Reader(
        [
            ScriptEntry(match="begin", calls=[*rooms, spawn(tmp_path, "left", "pair")]),
            ScriptEntry(match="go on", calls=[spawn(tmp_path, "right", "pair")]),
            "ok",
        ]
    )
    models["lead"] = model
    async with Terrarium(pwd=str(tmp_path), session_dir=tmp_path / "s") as engine:
        lead = await engine.add_creature(
            lead_config(tmp_path), llm=model, is_privileged=True
        )
        await lead.run("begin")
        asked = "which port?"
        room = engine._environments[lead.graph_id].shared_channels.get("pair")
        await wait_until(lambda: any(asked in m.content for m in room.history))
        await lead.run("go on")
        await wait_until(lambda: "RESULT of left" in read_by(model), what="the result")
        first = read(right.call_log[0])
        for text in ("do right", asked, "who has the plan?"):
            assert first.count(text) == 1

        # Without a task only the one that is named begins a turn.
        service = LocalTerrariumService(engine)
        late = {}
        for name in ("named", "other"):
            config = AgentConfig(name=name, input=InputConfig(type="none"))
            late[name] = llm = Reader(["read"] * 3)
            await engine.add_creature(config, llm=llm, graph=lead.graph_id)
        pair = lead.graph_id, "pair"
        await service.send_channel_message(*pair, "@named are you there?")
        for name in ("other", "named"):
            member = team(engine)[name].creature_id
            for way in ("send", "listen"):
                await service.wire_creature(lead.graph_id, member, "pair", way)
        await wait_until(lambda: late["named"].call_log, what="named to read")
        assert "are you there?" in read_by(late["named"])
        assert not late["other"].call_log
        other = team(engine)["other"]
        await other.run("hello")
        assert "who has the plan?" in read_by(late["other"])
        assert asked not in read_by(late["other"]), "that was for somebody else"
        for on_it in (False, True):
            await service.wire_creature(
                lead.graph_id, other.creature_id, "pair", "listen", enabled=on_it
            )
        await other.run("once more")
        assert read_by(late["other"]).count("who has the plan?") == 1
