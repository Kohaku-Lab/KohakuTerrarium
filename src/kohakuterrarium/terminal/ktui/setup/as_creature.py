"""Claude Code, Codex or Antigravity as a creature of the team: which one, what it needs, its model."""

import asyncio
from collections.abc import Coroutine
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Picker, Prompt

from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import system_language, text
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.pages.graph import adding
from kohakuterrarium.terminal.ktui.setup.steps import Steps
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.deferred import deferred_module

programs = deferred_module("kohakuterrarium.studio.setup.as_creature")

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

SIGN_IN = "kt login codex"


async def ask(shell: "KtuiShell") -> adding.Wanted | None:
    """What to add, ready to start; None when the user left."""
    return await _AsCreature(shell).ask()


class _AsCreature:
    def __init__(self, shell: "KtuiShell") -> None:
        self._shell = shell
        self._lang = system_language()
        self._steps = Steps(shell, SetupFlow(), self._lang)
        self._adding = getattr(shell.engine, "adding", None)

    async def ask(self) -> adding.Wanted | None:
        place = await adding.ask_machine(self._shell, self._adding)
        if place is None:
            return None
        home, machine = place
        there = machine or home
        while (program := await self._pick(there)) is not None:
            if program["asks_sign_in"]:
                await self._sign_in(there)
                continue
            if not program["usable"]:
                await self._steps.what_first(program)
                continue
            prepared = await self._prepared(program, there)
            if prepared is None:
                continue
            if wanted := await self._wanted(program, prepared, home, machine):
                return wanted
        return None

    async def _pick(self, machine: str) -> dict[str, Any] | None:
        """One of the programs, with its state on ``machine``."""
        looking = self._look(machine)
        rows = await self._meanwhile(say("Looking for the programs…"), looking)
        if rows is None:
            return None
        items = [
            {
                "label": row["name"],
                "detail": f"{row['detail']} {row['about']}",
                "value": row["id"],
            }
            for row in rows
        ]
        title = say("Which one works in this team?")
        picked = await self._shell.panel(Picker(items=items, title=title))
        return next((row for row in rows if row["id"] == picked), None)

    async def _look(self, machine: str) -> list[dict[str, Any]]:
        if self._adding is None:
            return await asyncio.to_thread(programs.look, self._lang)
        return await self._adding.programs(machine, self._lang)

    async def _prepared(
        self, program: dict[str, Any], machine: str
    ) -> dict[str, Any] | None:
        """The creature and the models of ``program``, once nothing is in the way."""
        doing = text("check.program.running", self._lang, program=program["name"])
        if program["installs"]:
            doing = text("cli.installing", self._lang, package=program["package"])
        while True:
            found = await self._meanwhile(doing, self._prepare(program["id"], machine))
            if found is None or "problem" not in found:
                return found
            chosen = await self._steps.solve(found["problem"])
            if chosen == "sign_in":
                await self._sign_in(machine)
            elif chosen != "retry":
                return None

    async def _prepare(self, program: str, machine: str) -> dict[str, Any]:
        if self._adding is None:
            return await programs.prepared_view(program, self._lang)
        return await self._adding.prepare(program, machine, self._lang)

    async def _wanted(
        self, program: dict[str, Any], prepared: dict[str, Any], home: str, machine: str
    ) -> adding.Wanted | None:
        """Its model and its name; the one chosen beforehand stands first."""
        first = prepared["model"]
        models = sorted(prepared["models"], key=lambda one: one["id"] != first)
        items = [{"label": one["name"], "value": one["id"]} for one in models]
        title = say("The model of {name}", name=program["name"])
        model = await self._shell.panel(Picker(items=items, title=title))
        if not model:
            return None
        taken = {entry.view.name for entry in self._shell.entries.values()}
        question = Prompt(
            question=say("Name"), value=_free(program["id"], taken), marked=True
        )
        name = str(await self._shell.panel(question) or "").strip()
        if not name:
            return None
        folder = ""
        if machine not in ("", home):
            folder = await adding.ask_folder(self._shell, self._adding, machine)
            if not folder:
                return None
        there = machine if folder else ""
        creature = prepared["creature"]
        return adding.Wanted(creature, name, there, folder, str(model))

    async def _sign_in(self, machine: str) -> None:
        """Signs in to ChatGPT where KT runs, or says how that is done there."""
        shell = self._shell
        here = self._adding is None or (
            machine == adding.HOST_NODE and is_local_endpoint(self._adding.server)
        )
        if here:
            await shell.sign_in.provider(programs.CODEX)
            return
        told = say(
            "Sign in on {machine}: {command}",
            machine=adding.named(machine),
            command=SIGN_IN,
        )
        shell.app.notify(told, "info")

    async def _meanwhile(self, title: str, work: Coroutine[Any, Any, Any]) -> Any:
        """The result of ``work``, with ``title`` on screen until then; esc gives it up."""
        shell = self._shell
        working = asyncio.create_task(work)
        esc = text("ktui.esc", self._lang)
        card = asyncio.create_task(shell.panel(Card(title=title, body=esc)))
        try:
            await asyncio.wait({working, card}, return_when=asyncio.FIRST_COMPLETED)
            if not working.done():
                return None
            return await working
        except Exception as error:
            shell.app.notify(one_line(str(error), 300), "error")
            return None
        finally:
            working.cancel()
            card.cancel()
            await asyncio.gather(working, card, return_exceptions=True)


def _free(name: str, taken: set[str]) -> str:
    """``name``, numbered while another creature has it."""
    free, number = name, 2
    while free in taken:
        free, number = f"{name}-{number}", number + 1
    return free


__all__ = ["ask"]
