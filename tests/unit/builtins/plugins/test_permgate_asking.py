"""One answer for the whole KT, and approvals that a session remembers."""

import asyncio
import json
from types import SimpleNamespace

import pytest

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.remembered as remembered
from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.bash.bash import BashTool
from kohakuterrarium.builtins.tools.browser.act import BrowserActTool
from kohakuterrarium.builtins.tools.browser.tabs import BrowserTabsTool
from kohakuterrarium.builtins.tools.computer.do import ComputerDoTool
from kohakuterrarium.builtins.tools.computer.look import ComputerLookTool
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.host_resources import TERRARIUM_ENGINE_KEY
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext
from kohakuterrarium.modules.plugin.manager.manager import PluginManager


class _Router:
    """Keeps questions open until a reply is submitted."""

    def __init__(self):
        self.open = {}
        self.asked = 0

    async def emit_and_wait(self, event, timeout_s=None):
        self.asked += 1
        self.offers = event.payload["options"]
        self.open[event.id] = asyncio.get_running_loop().create_future()
        return await self.open[event.id]

    def submit_reply(self, reply):
        self.open.pop(reply.event_id).set_result(reply)

    def answer(self, action):
        (event_id,) = self.open
        self.submit_reply(SimpleNamespace(event_id=event_id, action_id=action))


def _engine(folder, host=True):
    return SimpleNamespace(session_dir=str(folder), host_resources=host)


async def _creature(engine, environment=None, state=None, **options):
    """A creature with a gate of its own: ``call`` runs a tool through it."""
    if environment is None:
        environment = Environment()
        environment.register(TERRARIUM_ENGINE_KEY, engine)
    router = _Router()
    store = SimpleNamespace(state=state) if state is not None else None
    host = SimpleNamespace(
        output_router=router, environment=environment, session_store=store
    )
    gates = PluginManager()
    gate = PermGatePlugin(**options)
    gates.register(gate)
    await gates.load_all(PluginContext(agent_name="c", _host_agent=host))

    async def call(tool="bash", runs=None):
        await gate.pre_tool_execute({"command": "x"}, tool_name=tool, tool=runs)

    return SimpleNamespace(
        call=call, router=router, environment=environment, gates=gates, gate=gate
    )


async def _asked(creature, tool="bash"):
    turn = asyncio.create_task(creature.call(tool))
    while not creature.router.open:
        await asyncio.sleep(0)
    return turn


async def test_never_ask_again_lets_every_running_creature_go_on(tmp_path):
    first = await _creature(_engine(tmp_path / "a" / "s"))
    second = await _creature(_engine(tmp_path / "b" / "s"))
    turns = [await _asked(first), await _asked(second)]
    first.router.answer("never_ask")
    await asyncio.wait_for(asyncio.gather(*turns), 30)
    await second.call("write")
    assert (first.router.asked, second.router.asked) == (1, 1)
    later = await _creature(_engine(tmp_path / "a" / "s"))
    await later.call()
    assert later.router.asked == 0


async def test_an_accounts_answer_is_about_its_own_creatures(tmp_path):
    own = await _creature(_engine(tmp_path / "ann" / "s", host=False))
    other = await _creature(_engine(tmp_path / "bob" / "s", host=False))
    turn, open_one = await _asked(own), await _asked(other)
    own.router.answer("never_ask")
    await asyncio.wait_for(turn, 30)
    assert other.router.open and not asking.is_off(asking.host_file())
    # The host's answer reaches every account that has none of its own.
    asking.turn_off(asking.host_file())
    await asyncio.wait_for(open_one, 30)
    asking.save(tmp_path / "bob" / asking.host_file().name, asking.ASK)
    turn = await _asked(other)
    other.router.answer("allow_once")
    await turn


@pytest.mark.parametrize("host", [True, False])
@pytest.mark.parametrize("before", ["", asking.ASK])
async def test_taking_back_never_ask_again_restores_what_each_creature_did(
    tmp_path, host, before
):
    """Lost otherwise: a creature that was told to go ahead or to ask on its own."""
    engine = _engine(tmp_path / "s", host=host)
    file = asking.host_file() if host else tmp_path / asking.host_file().name
    if before:
        asking.save(file, before)
    was = file.read_text() if before else None
    told_to, plain, since = [await _creature(engine, state={}) for _ in range(3)]
    told_to.gates.enable("permgate")
    turn = await _asked(plain)
    ((question, _),) = plain.router.open.items()
    plain.router.answer("never_ask")
    await asyncio.wait_for(turn, 30)
    assert plain.router.offers[-1]["reach"] == (asking.ALL if host else asking.MINE)
    for creature in (told_to, plain):
        await creature.call()
    since.gates.enable("permgate")
    since_asks = await _asked(since)

    assert not asking.go_back(file, "permgate_other")
    assert asking.ended_with(file) == question and asking.go_back(file, question)
    assert (file.read_text() if file.exists() else None) == was
    for creature in (told_to, plain, since):
        turn = since_asks if creature is since else await _asked(creature)
        creature.router.answer("allow_once")
        await asyncio.wait_for(turn, 30)

    # Once something else is chosen there is nothing to take back.
    turn = await _asked(plain)
    ((question, _),) = plain.router.open.items()
    plain.router.answer("never_ask")
    await asyncio.wait_for(turn, 30)
    asking.save(file, asking.FREE)
    assert not asking.go_back(file, question)
    assert asking.is_off(file)


@pytest.mark.parametrize("saved", [True, False])
async def test_a_gate_switched_on_by_hand_asks_alone_until_never_is_said_anew(
    tmp_path, saved
):
    engine = _engine(tmp_path / "s")
    creature, other = [
        await _creature(engine, state={} if saved else None) for _ in range(2)
    ]
    asking.turn_off(asking.host_file())
    creature.gates.enable("permgate", by_hand=False)
    await creature.call()
    creature.gates.enable("permgate")
    turn = await _asked(creature)
    await other.call()
    assert other.router.asked == 0
    asking.turn_off(asking.host_file())
    await asyncio.wait_for(turn, 30)
    await creature.call()
    assert creature.router.asked == 1


async def test_a_gate_switched_off_by_hand_lets_through_what_is_asked(tmp_path):
    creature = await _creature(_engine(tmp_path / "s"), state={})
    other = await _creature(_engine(tmp_path / "s"), state={})
    turns = [await _asked(creature), await _asked(other)]
    creature.gates.disable("permgate")
    await asyncio.wait_for(turns[0], 30)
    assert other.router.open
    other.router.answer("allow_once")
    await turns[1]


@pytest.mark.parametrize("saved", [True, False])
async def test_always_allow_is_remembered_with_the_session(tmp_path, saved):
    state = {} if saved else None
    engine = _engine(tmp_path / "s")
    first = await _creature(engine, state=state)
    turn = await _asked(first)
    first.router.answer("allow_session")
    await turn
    # Another creature of the session, or the same one after a resume.
    environment = None if saved else first.environment
    second = await _creature(engine, environment, state)
    await second.call()
    assert second.router.asked == 0
    turn = await _asked(second, "write")
    second.router.answer("allow_once")
    await turn
    elsewhere = await _creature(engine, state={} if saved else None)
    turn = await _asked(elsewhere)
    elsewhere.router.answer("allow_once")
    await turn


async def test_always_allow_answers_what_the_session_asks_already(tmp_path):
    """Questions of the same tool that are open meanwhile need no answer of their own."""
    engine, state = _engine(tmp_path / "s"), {}
    first, second = [await _creature(engine, state=state) for _ in range(2)]
    other_tool = await _creature(engine, state=state)
    elsewhere = await _creature(engine, state={})
    turns = [await _asked(first), await _asked(second)]
    open_ones = [await _asked(other_tool, "write"), await _asked(elsewhere)]
    first.router.answer("allow_session")
    await asyncio.wait_for(asyncio.gather(*turns), 30)
    assert other_tool.router.open and elsewhere.router.open
    for creature in (other_tool, elsewhere):
        creature.router.answer("allow_once")
    await asyncio.gather(*open_ones)


@pytest.mark.parametrize(
    ("yes_to", "covered", "entry"),
    [
        (BrowserActTool(), BrowserTabsTool(), "browser_*"),
        (ComputerLookTool(), ComputerDoTool(), "computer_*"),
    ],
)
@pytest.mark.parametrize("saved", [True, False])
async def test_always_allow_of_one_tool_of_a_screen_covers_the_others(
    tmp_path, saved, yes_to, covered, entry
):
    creature = await _creature(_engine(tmp_path / "s"), state={} if saved else None)
    asked = asyncio.create_task(creature.call(yes_to.tool_name, yes_to))
    while not creature.router.open:
        await asyncio.sleep(0)
    creature.router.answer("allow_session")
    await asked
    await creature.call(covered.tool_name, covered)
    assert creature.router.asked == 1
    turn = await _asked(creature)
    creature.router.answer("deny")
    with pytest.raises(PluginBlockError):
        await turn
    # it is one entry, so one press takes it back
    source = remembered.context_of(creature.gate._context.host_agent)
    assert remembered.allowed_tools(source) == [entry]


@pytest.mark.parametrize("saved", [True, False])
async def test_one_always_allow_is_listed_and_taken_back(tmp_path, saved):
    creature = await _creature(_engine(tmp_path / "s"), state={} if saved else None)
    for tool in ("write", "bash"):
        turn = await _asked(creature, tool)
        creature.router.answer("allow_session")
        await turn
    host = creature.gate._context.host_agent
    source = host.session_store.state if saved else remembered.context_of(host)
    assert remembered.allowed_tools(source) == ["bash", "change_files"]
    assert remembered.take_back(source, "bash")
    assert not remembered.take_back(source, "bash")
    assert remembered.allowed_tools(remembered.context_of(host)) == ["change_files"]
    # A yes to one way of changing files is one to all of them.
    for tool in ("write", "edit", "multi_edit", "notebook_edit"):
        await creature.call(tool)
    turn = await _asked(creature)
    creature.router.answer("allow_once")
    await turn


def test_an_unreadable_choice_counts_as_none():
    asking.save(asking.host_file(), asking.FREE)
    asking.host_file().write_text("{", encoding="utf-8")
    assert asking.load(asking.host_file()) == ""
    assert not asking.is_off(asking.host_file())


@pytest.mark.parametrize(
    ("gated", "kind", "asks_about"),
    [
        (["browser_navigate"], "open", "browser_navigate"),
        (["browser_navigate"], "goto", "browser_navigate"),
        (["browser_navigate"], "click", None),
        (["browser_act", "browser_navigate"], "open", "browser_act"),
    ],
)
async def test_a_list_that_opens_an_address_is_asked_about_like_the_tool_for_it(
    tmp_path, gated, kind, asks_about
):
    creature = await _creature(_engine(tmp_path / "s"), gated_tools=gated)
    asked = []

    async def refuse(event, timeout_s=None):
        asked.append(event.payload["tool"])
        return SimpleNamespace(event_id=event.id, action_id="deny", values={})

    creature.router.emit_and_wait = refuse
    step = {"kind": kind} | (
        {"ref": "e1"} if kind == "click" else {"url": "http://a.test"}
    )
    inside = [{"kind": "repeat", "times": 2, "steps": [step]}]
    args = {"content": f"Now:\n```json\n{json.dumps(inside)}\n```"}
    tool = get_builtin_tool("browser_act")

    async def call():
        await creature.gate.pre_tool_execute(args, tool_name="browser_act", tool=tool)

    if asks_about is None:
        await call()
        assert asked == []
        return
    with pytest.raises(PluginBlockError):
        await call()
    assert asked == [asks_about], "one question for one call"


@pytest.mark.parametrize("skips", [True, False])
@pytest.mark.parametrize(
    ("gated", "tool", "times"),
    [([], "ask", 0), (["*"], "ask", 0), (["ask"], "ask", 1), ([], "bash", 1)],
)
async def test_a_question_to_the_user_needs_no_yes_unless_it_is_named(
    tmp_path, gated, tool, times, skips
):
    creature = await _creature(
        _engine(tmp_path / "s"), gated_tools=gated, skip_unchanging=skips
    )
    turn = asyncio.create_task(creature.call(tool, runs=get_builtin_tool(tool)))
    await asyncio.wait({turn}, timeout=0.05)
    assert creature.router.asked == times
    if times:
        creature.router.answer("allow_once")
    await asyncio.wait_for(turn, 30)


@pytest.mark.parametrize(
    ("command", "asked"),
    [("ls -l --time-style=long-iso", 0), ("ls > names.txt", 1)],
)
async def test_a_command_that_only_reads_is_not_asked_about(tmp_path, command, asked):
    creature = await _creature(_engine(tmp_path / "s"), skip_unchanging=True)
    call = creature.gate.pre_tool_execute(
        {"command": command}, tool_name="bash", tool=BashTool()
    )
    turn = asyncio.create_task(call)
    await asyncio.wait({turn}, timeout=0.05)
    assert creature.router.asked == asked
    if asked:
        creature.router.answer("allow_once")
    await asyncio.wait_for(turn, 30)


@pytest.mark.parametrize(
    "answer", [False, None, "yes", ["read", "wire"], AttributeError("no list")]
)
async def test_a_tool_without_a_clear_answer_is_asked_about(tmp_path, answer):
    """Only a plain True lets a call pass that the gate would ask about."""

    class Many(BashTool):
        def only_reads(self, args, context=None):
            if isinstance(answer, Exception):
                raise answer
            return answer

    creature = await _creature(_engine(tmp_path / "s"), skip_unchanging=True)
    turn = asyncio.create_task(creature.call(runs=Many()))
    await asyncio.wait({turn}, timeout=0.05)
    assert creature.router.asked == 1
    creature.router.answer("allow_once")
    await asyncio.wait_for(turn, 30)
