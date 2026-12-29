"""What belongs to the tab in view, and questions that are open when the terminal ends."""

import asyncio

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.user_command.base import BaseUserCommand, UserCommandResult
from kohakuterrarium.terminal.textual.widgets.input import ChatInput
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.terminal.full_terminal import full_terminal, words
from tests.helpers.waiting import wait_until


class _Command(BaseUserCommand):
    description = "For the tests"

    def __init__(self, name, *aliases):
        self.name, self.aliases = name, list(aliases)

    async def _execute(self, args, context):
        return UserCommandResult()


class _Extra(BasePlugin):
    name = "extra"

    def contribute_user_commands(self):
        return {"zinc": _Command("zinc")}


async def _agent(*commands):
    return await Agent.build(
        AgentConfig(name="creature", system_prompt="plain"),
        llm=ScriptedLLM(["ok"]),
        user_commands={command.name: command for command in commands},
        plugins=[_Extra()],
    )


async def _go_to(screen, name):
    screen.app.query_one("#chat-tabs").active = screen.session._get_chat_scroll_id(
        name
    ).replace("chat-", "tab-")
    await screen.pilot.pause()


async def test_the_side_panel_is_about_the_creature_in_view():
    async with full_terminal("alice", "bob") as screen:

        async def panel(*lines):
            await wait_until(
                lambda: all(
                    line in words(screen.app.query_one("#session-panel"))
                    for line in lines
                ),
                timeout=10,
                what=lines,
            )

        for name in ("alice", "bob"):
            screen.tell(
                name,
                "session_info",
                session_id="sid",
                llm_name=f"provider/{name}",
                agent_name=name,
                config_name=f"{name}-config",
                config_ref=f"creatures/{name}.yaml",
            )
        alice = "config: alice-config (creatures/alice.yaml)"
        await panel(alice, "model: provider/alice")
        # another model for bob, and news of alice that does not name hers
        screen.tell("bob", "session_info", llm_name="provider/new", agent_name="bob")
        screen.tell("alice", "session_info", agent_name="alice")
        await screen.pilot.pause()
        await panel(alice, "model: provider/alice")
        await _go_to(screen, "bob")
        await panel("config: bob-config (creatures/bob.yaml)", "model: provider/new")


async def test_the_commands_offered_are_those_of_the_creature_in_view():
    agents = {
        "alice": await _agent(_Command("zebra")),
        "bob": await _agent(_Command("zoom", "zo")),
    }
    async with full_terminal("alice", "bob") as screen:
        session = screen.session
        session.resolve_tab_agent = agents.get
        for name, agent in agents.items():
            session.watch_command_agent(name, agent)
        session.refresh_command_hints_for_tab("alice")

        async def offers(hint):
            box = screen.app.query_one("#input-box", ChatInput)
            box.focus()
            box.clear()
            await screen.pilot.press("/", "z")
            await wait_until(
                lambda: words(screen.app.query_one("#quick-status")).strip() == hint,
                timeout=10,
                what=hint,
            )

        await offers("/zebra  /zinc")
        agents["bob"].plugins.disable("extra")
        await offers("/zebra  /zinc")
        agents["alice"].plugins.disable("extra")
        await offers("/zebra")
        await _go_to(screen, "bob")
        await offers("/zo  /zoom")
        agents["bob"].plugins.enable("extra")
        await offers("/zinc  /zo  /zoom")


async def test_open_questions_end_with_the_terminal():
    async with full_terminal() as screen:
        session = screen.session
        options = [{"value": "one", "label": "One"}]
        chosen = asyncio.create_task(session.show_selection_modal("Pick", options))
        await screen.pilot.pause()
        await screen.pilot.press("enter")
        assert await asyncio.wait_for(chosen, 5) == "one"

        open_still = [
            asyncio.create_task(session.show_selection_modal("Pick", options)),
            asyncio.create_task(session.show_confirm_modal("Continue?")),
        ]
        await screen.pilot.pause()
        session.stop()
        answers = await asyncio.wait_for(asyncio.gather(*open_still), 5)
        assert answers == [None, False]


@pytest.mark.parametrize("steps", [1, 2, 3])
@pytest.mark.parametrize("kind", ["selection", "confirm"])
async def test_the_terminal_ends_in_the_moment_a_question_opens(kind, steps):
    """Fault: it ended with an error, for the question did not find its own parts."""
    async with full_terminal() as screen:
        session = screen.session
        if kind == "confirm":
            asked, unanswered = session.show_confirm_modal("Continue?"), False
        else:
            options = [{"value": "one", "label": "One"}]
            asked, unanswered = session.show_selection_modal("Pick", options), None
        answer = asyncio.create_task(asked)
        for _ in range(steps):
            await asyncio.sleep(0)
        session.stop()
        assert await asyncio.wait_for(answer, 5) is unanswered
