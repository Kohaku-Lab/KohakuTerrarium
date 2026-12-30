"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.shell.input`."""

import asyncio
from contextlib import asynccontextmanager
from functools import partial
from types import SimpleNamespace

import pytest
from kohakutui import App

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.typed_inputs import leave_unsent, left_waiting
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.shell.input import ShellInput
from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.wording.answered import part_of_quote, quote_of
from tests.helpers.waiting import wait_until


class Typing:
    """ktui with one creature, of which only the model is scripted."""

    def __init__(self, shell, creature, llm):
        self.shell, self.app = shell, shell.app
        self.agent, self.llm = creature.agent, llm

    def screen(self) -> str:
        return "\n".join(self.app.screen())

    async def shows(self, *texts: str) -> None:
        await wait_until(
            lambda: all(text in self.screen() for text in texts),
            what=f"{texts} on the screen",
        )

    async def sends(self, text: str, key: str = "enter") -> None:
        self.app.inject({"text": text})
        await self.shows(text)
        self.app.inject({"key": key})

    def box(self) -> str:
        """The input box: its border, which tells what is answered, and the text."""
        rows = self.app.screen()
        top = max(i for i, row in enumerate(rows) if "╭─" in row)
        return "\n".join(rows[top : top + 2])


@asynccontextmanager
async def _typing(folder, script, unsent=(), columns=100, model=""):
    """``unsent`` are messages of an earlier process, which the user decides about;
    ``model`` is what the creature is said to run."""
    app = App(backend="test", size=(columns, 30), interrupt="event", mode="fullscreen")
    llm = ScriptedLLM(script)
    config = AgentConfig(
        name="ann",
        system_prompt="You help.",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
    )
    async with Terrarium(pwd=str(folder)) as engine:
        path = str(folder / "ann.kohakutr")
        creature = await engine.add_creature(config, llm=llm, session=path)
        for one in unsent:
            leave_unsent(creature.agent.session_store, "ann", one)
            creature.agent.hold_unsent(one)
        settings = KtuiConfig(renderer="fullscreen")
        shell = KtuiShell(engine, creature.creature_id, settings, app=app)
        view = shell.attach(creature).view
        view.wait_for(creature.agent.waiting_events)
        view.usage.model = model or view.usage.model
        running = asyncio.create_task(shell.run())
        try:
            await shell.mounted.wait()
            yield Typing(shell, creature, llm)
        finally:
            shell.exit()
            await asyncio.wait_for(running, 30)


@pytest.mark.parametrize(
    ("columns", "shown"),
    [
        (100, "gemini-4-helium-preview · Mode auto · Thinking xhigh ─╮"),
        (56, "gemini-4-helium-preview · auto · xhigh ─╮"),
        (44, "gemini-4-helium-preview ─╮"),
        (30, "gemini-4-hel…-preview ─╮"),
    ],
)
async def test_the_input_names_the_model_however_narrow_it_is(columns, shown, tmp_path):
    model = "agy/gemini-4-helium-preview@mode=auto,thought_level=xhigh"
    async with _typing(tmp_path, [], columns=columns, model=model) as typing:
        await typing.shows(shown)


@pytest.mark.parametrize(
    ("key", "at_once", "then"),
    [
        ("ctrl+s", False, ["This now", "First waits"]),
        # The key is read while the input box still counts as empty.
        ("ctrl+s", True, ["This now", "First waits"]),
        ("enter", False, ["First waits", "This now"]),
    ],
)
async def test_only_send_now_goes_before_what_waits(key, at_once, then, tmp_path):
    story = ScriptEntry("Once there was a newt. " * 500, delay_per_chunk=0.05)
    async with _typing(tmp_path, [story, *["Yes."] * 3]) as typing:
        await typing.sends("Tell me a story")
        await typing.shows("Once there was")
        await typing.sends("First waits")
        await typing.shows("queued · First waits")
        if at_once:
            typing.app.inject({"burst": "This now"}, {"key": key})
        else:
            await typing.sends("This now", key)
        if key == "enter":
            await typing.shows("queued · This now")
            story.delay_per_chunk = 0
        await wait_until(
            lambda: all(one in str(typing.llm.call_log[-1]) for one in then),
            what="both read",
        )
        read = str(typing.llm.call_log[-1])
        assert sorted(then, key=read.index) == then


async def test_an_attached_session_tells_the_server():
    calls = []

    async def post(path, body=None):
        calls.append((path.rsplit("/", 1)[-1], body))

    turns = []
    session = RemoteSession("http://kt", "s1")
    session.post, session.spawn = post, turns.append
    agent = RemoteCreature(session, {"creature_id": "c", "name": "c"}).agent
    agent.interrupt()
    agent.interrupt(send_now="p1")
    for turn in turns:
        await turn
    assert calls == [("interrupt", None), ("interrupt", {"send_now": "p1"})]


async def test_ctrl_x_puts_a_message_that_was_not_sent_back_as_it_was(tmp_path):
    """With what it answers, and without what was picked for another one meanwhile."""
    quote = part_of_quote(quote_of("creature", "On the stove.", 1))
    unsent = [
        {"id": "p1", "content": [quote, {"type": "text", "text": "Is it hot?"}]},
        {"id": "p2", "content": "are you there"},
    ]
    unsent = [{**one, "boot_id": "", "ts": 0.0} for one in unsent]
    async with _typing(tmp_path, ["On the stove."], unsent) as typing:
        store = typing.agent.session_store
        await typing.sends("Where is the kettle")
        await typing.shows("● On the stove.")
        typing.app.inject({"key": "ctrl+up"}, {"key": "a"})
        await wait_until(lambda: "↳" in typing.box(), what="the picked one")
        typing.app.inject({"key": "ctrl+x"})
        await wait_until(lambda: "are you there" in typing.box(), what="the newest")
        assert "↳" not in typing.box()
        typing.app.inject({"key": "ctrl+x"})
        await wait_until(lambda: "Is it hot?" in typing.box(), what="the other one")
        assert "ann ↳ On the stove." in typing.box()
        typing.app.inject({"key": "ctrl+x"})
        await typing.shows("nothing queued")
        await wait_until(lambda: not left_waiting(store, "ann"), what="an empty file")


@pytest.mark.parametrize(
    "outcome, stays", [(True, False), (False, True), (RuntimeError("no"), True)]
)
async def test_a_kept_message_leaves_the_file_once_a_turn_had_it(
    outcome, stays, tmp_path
):
    store = SessionStore(tmp_path / "s.kohakutr")
    on_disk = []

    async def inject_input(content, **options):
        on_disk.extend(one["content"] for one in left_waiting(store, "c"))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    agent = SimpleNamespace(session_store=store, inject_input=inject_input)
    creature = SimpleNamespace(creature_id="c", name="c", agent=agent)
    shell = SimpleNamespace(
        is_busy=lambda entry: False,
        engine=None,
        _sending={},
        _typed={},
        _turns=set(),
        spawn=asyncio.create_task,
        refresh=lambda: None,
    )
    shell._inject = partial(ShellInput._inject, shell)
    try:
        target = SimpleNamespace(creature=creature, agent=agent)
        ShellInput.deliver(shell, target, "hi", "hi")
        await asyncio.wait(shell._turns)
        assert on_disk == ["hi"]
        left = [one["content"] for one in left_waiting(store, "c")]
        assert left == (["hi"] if stays else [])
    finally:
        store.close(update_status=False)
