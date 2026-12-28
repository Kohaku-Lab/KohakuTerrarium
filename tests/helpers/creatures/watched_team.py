"""A team in which everything a creature can wait for is open at once, and its user."""

import asyncio
import re
from functools import partial
from pathlib import Path

import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.studio.sessions.live.registry as registry
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.studio.node.attach import chat
from kohakuterrarium.studio.sessions.creature.cut_off import cut_off_id, go_on_with
from kohakuterrarium.studio.sessions.lifecycle import start_terrarium
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.kept_inputs import has_input
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until

# Each thing that is said or done once carries one of these, to be found again.
TOKEN = re.compile(r"~\w+~")
WORDS = [f"w{number:03}" for number in range(60)]
MARK = """
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult

class Mark(BaseTool):
    tool_name = "mark"
    description = "Mark a thing. Use it when told to."
    execution_mode = ExecutionMode.DIRECT

    def get_parameters_schema(self):
        return {"type": "object", "properties": {"what": {"type": "string"}}}

    async def _execute(self, args, context=None):
        return ToolResult(output="marked " + args["what"], exit_code=0)
"""
ADA = """tools:
  - {name: mark, type: custom, module: ./mark.py, class: Mark}
  - {name: bash, type: builtin}
  - {name: ask, type: builtin}
subagents:
  - {name: explore, type: builtin}
"""
# What bob says at the end of a turn goes to ada.
BOB = "output_wiring:\n  - {to: ada, with_content: true}\n"
TEAM = """terrarium:
  name: team
  creatures:
    - {name: ada, base_config: ./ada, channels: {listen: [room], can_send: [room]}}
    - {name: bob, base_config: ./bob, channels: {listen: [room], can_send: [room]}}
  channels:
    room: {description: all}
"""


def write_team(folder: Path, tool_format: str) -> Path:
    for name, more in (("ada", ADA), ("bob", BOB)):
        (folder / name).mkdir(parents=True)
        (folder / name / "mark.py").write_text(MARK, encoding="utf-8")
        config = f"name: {name}\nsystem_prompt: You are {name.upper()}.\n"
        (folder / name / "config.yaml").write_text(
            f"{config}tool_format: {tool_format}\n{more}", encoding="utf-8"
        )
    recipe = folder / "terrarium.yaml"
    recipe.write_text(TEAM, encoding="utf-8")
    return recipe


def text_of(messages: list[dict], *roles: str) -> str:
    return " ".join(str(m.get("content") or "") for m in messages if m["role"] in roles)


def _in_text(call: tuple[str, dict]) -> str:
    name, args = call
    given = "\n".join(f"@@{key}={value}" for key, value in args.items())
    return f"[/{name}]\n{given}\n[{name}/]"


class TeamModel(ScriptedLLM):
    """Takes the next step that its conversation does not show, else says what is new.

    ``ada`` goes through the steps, then writes ``WORDS``; ``bob`` marks what it repeats
    with an H, so that it differs from what it heard.
    """

    def __init__(self, nap: str, tool_format: str) -> None:
        self._native = tool_format == "native"
        first = ScriptEntry(calls=[("mark", {})]) if self._native else ScriptEntry("")
        super().__init__([first])
        bash = {"command": nap, "run_in_background": True}
        self._steps = [
            {"~M1~": ("mark", {"what": "~M1~"}), "~B1~": ("bash", bash)},
            {
                "~E1~": ("explore", {"task": "Look for ~E1~"}),
                "~M2~": ("mark", {"what": "~M2~"}),
                "~G1~": ("group_send", {"to": "bob", "message": "psst ~G1~"}),
            },
            {"~Q1~": ("ask", {"title": "Which ~Q1~", "wait": True})},
            {"~Q2~": ("ask", {"title": "And ~Q2~"})},
        ]

    def _find_entry(self, messages):
        whole = " ".join(map(str, messages))
        is_ada, is_bob = "You are ADA" in whole, "You are BOB" in whole
        for step in self._steps if is_ada and "~U1~" in whole else ():
            if calls := [call for token, call in step.items() if token not in whole]:
                if self._native:
                    return ScriptEntry(response="Now. ", calls=calls)
                return ScriptEntry("\n".join(["Now.", *map(_in_text, calls)]))
        answered = text_of(messages, "assistant")
        if is_bob:
            answered += answered.replace("~H", "~")
        given = TOKEN.findall(text_of(messages, "user", "tool"))
        new = [one for one in dict.fromkeys(given) if one not in answered]
        if is_bob:
            new = [one.replace("~", "~H", 1) for one in new]
        words = [word for word in WORDS if word not in answered]
        if is_ada and "~U1~" in new:
            said = " ".join(["", *words, "Read:", *new])
            return ScriptEntry(response=said, delay_per_chunk=0.01)
        return ScriptEntry(response=" ".join(["Read:", *new]))


class Client:
    """A page that keeps every frame it is sent."""

    def __init__(self) -> None:
        self.frames: list[dict] = []

    def put_nowait(self, frame: dict) -> None:
        self.frames.append(frame)


class World:
    """One process of KT with the team in it, and the user at its page."""

    def __init__(self, home: Path) -> None:
        run_state.begin_boot()
        # A new process does not know what an earlier one confirmed.
        chat._taken = SeenMessages()
        self.engine = Terrarium(served=True, session_dir=str(home / "sessions"))
        self.service = LocalTerrariumService(self.engine)
        self.client = Client()

    async def start(self, recipe: Path, work: Path) -> None:
        await start_terrarium(self.service, config_path=str(recipe), pwd=str(work))
        self._open_page()

    async def restore(self) -> None:
        """Bring back what the last process had, as a server does that starts."""
        found = await restore_live_sessions(lambda _folder: self.service)
        assert [one["status"] for one in found] == ["restored"], found
        self._open_page()

    def _open_page(self) -> None:
        there = {one.name: one for one in self.engine.list_creatures()}
        self.ada, self.bob = there["ada"], there["bob"]
        self.questions = self.ada.agent.output_router.widgets.questions
        self._page = chat.ChatConnection(
            self.service,
            self.client,
            self.ada,
            session_id=self.ada.graph_id,
            called="ada",
            authority=CommandAuthority(),
        )
        self._page.open()

    async def type(self, text: str) -> None:
        """Send ``text`` to ada; over when the page is told that KT has it."""
        self._page.handle(
            {"type": "input", "content": text, "event_id": text, "confirm": text}
        )
        await wait_until(partial(self._has_taken, text), what=f"{text} to be taken")

    def _has_taken(self, text: str) -> bool:
        taken = (f["id"] for f in self.client.frames if f["type"] == "input_taken")
        return text in taken

    async def tell_all(self, text: str) -> None:
        await self.service.send_channel_message(self.ada.graph_id, "room", text)

    async def asked(self, token: str) -> None:
        await wait_until(
            lambda: any(token in str(one.spec) for one in self.questions.open()),
            what=token,
        )

    def answer(self, text: str) -> bool:
        """Answer the oldest open question; False when there is none."""
        for one in self.questions.open():
            reply = {"action_id": "submit", "values": {"text": text}}
            self._page.handle({"type": "ui_reply", "event_id": one.id, **reply})
            return True
        return False

    def heard(self, creature) -> list[dict]:
        """The last request of ``creature``, slips included, and what came of it."""
        said = creature.agent.controller.conversation.to_messages()
        last = [m for m in said if m["role"] == "assistant"][-1:]
        return [*(creature.agent.llm.call_log or [()])[-1], *last]

    def _rests(self) -> bool:
        if any(one["wait"] for one in self.questions.listed):
            return True
        return all(
            not has_input(one)
            and not one.agent.is_processing
            and not one.agent._event_inbox
            and not one.agent.executor.get_running_jobs()
            and not one.agent.subagent_manager.get_running_jobs()
            for one in (self.ada, self.bob)
        )

    async def rest(self) -> None:
        """Until nobody does anything but wait for the user, for a while."""
        for _ in range(6):
            await wait_until(self._rests, timeout=12, what="the end of all turns")
            await asyncio.sleep(0.03)

    async def go_on(self) -> None:
        """Press Continue for all that the kill cut off."""
        cuts = {
            (one.turn_status() or {}).get("restart", {}).get("id")
            for one in (self.ada, self.bob)
        }
        for cut in cuts - {None}:
            assert await go_on_with(self.service, self.ada.graph_id, cut_off_id(cut))

    async def end(self) -> None:
        await self._page.close()
        await self.engine.shutdown()
        registry.close_all()


__all__ = ["TOKEN", "WORDS", "TeamModel", "World", "text_of", "write_team"]
