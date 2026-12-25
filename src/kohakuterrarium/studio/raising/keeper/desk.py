"""What the tools of the keeper work with: the one creature it raises."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.incoming.pending import PENDING_ID_KEY, new_pending_id
from kohakuterrarium.core.incoming.ways import KT, WAY
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.modules.tool.base import ToolContext, ToolResult
from kohakuterrarium.studio.editors.creature_files import own_files
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.raising.keeper.offers import offers
from kohakuterrarium.studio.raising.needs import needs_of

DESK_KEY = "raising.keeper"
SECTION = "raising.keeper"
RESULT_CHARS = 600
# How the record of the trial names the one that sent a message.
KEEPER = "keeper"


_TRIED = "[What the user tried with the creature since, and what it answered:]"
_WENT_BACK = (
    "[The user compared and went back to an earlier state of the creature, made for: "
    "{why}\nRead its files again before you change them.]"
)
_LACKS = (
    "[The user has not given {names} yet. The page shows them a field for it above "
    "both conversations; in a terminal it is in `/studio`, at this creature.]"
)
_IN_USE = (
    "The creature is answering the user right now, and takes changed files when it is "
    "done. Try again when it has answered."
)


class KeeperDesk:
    """The way of the keeper to its creature.

    ``raising`` is the :class:`~kohakuterrarium.studio.raising.sessions.Raising` of it.
    """

    def __init__(self, raising: Any) -> None:
        self._raising = raising

    @property
    def folder(self) -> Path:
        return self._raising.folder

    def section(self) -> str:
        """The part of the system prompt that says which creature it is."""
        return (
            "## The creature you raise\n\n"
            f"Its folder is `{self._shown()}/`; `config.yaml` is in there."
        )

    def _shown(self) -> str:
        try:
            return self.folder.relative_to(self._raising.workspace).as_posix()
        except ValueError:
            return self.folder.as_posix()

    async def keep(self, asked_for: str) -> None:
        """Keep its files as they are now, for the user to compare and take back."""
        await self._raising.keep_before(asked_for)

    async def went_back(self) -> str:
        """That the user went back to an earlier state of the creature, or nothing."""
        why = await self._raising.went_back()
        return _WENT_BACK.format(why=why) if why else ""

    async def tried(self) -> str:
        """What the user tried since the keeper last heard of the trial, or nothing."""
        lines = []
        for one in await self._raising.tried():
            lines += [f"> {one['user']}", one["reply"] or "(it said nothing)", ""]
        return "\n".join([_TRIED, *lines]).strip() if lines else ""

    async def note_made(self) -> None:
        await self._raising.note_made()

    # ── looking ──────────────────────────────────────────────────

    async def look(self) -> str:
        """Its files, what it can do with them, and what is wrong with them."""
        files = await asyncio.to_thread(own_files, self.folder)
        lines = [f"Files in {self._shown()}/:"]
        lines += [f"- {one.relative_to(self.folder).as_posix()}" for one in files]
        try:
            config = await asyncio.to_thread(load_agent_config, self.folder)
        except KTError as exc:
            return "\n".join([*lines, "", f"KT cannot load it: {exc}"])
        await self._raising.open("trial")
        trial = (await self._raising.look())["trial"]
        if fault := trial["fault"]:
            return "\n".join([*lines, "", f"KT cannot load it: {fault}"])
        agent = await self._trial_agent()
        lines += ["", f"Name: {config.name}", f"Model: {agent.llm_identifier()}"]
        apart = " (made for the trial)" if trial["apart"] else " (chosen by the user)"
        lines.append(f"The trial works in: {trial['works_in']}{apart}")
        lines.append(_listed("Tools", agent.registry.list_tools()))
        lines.append(
            _listed("Sub-agents", agent.subagent_manager.list_subagents() or [])
        )
        lines.append(
            _listed("Triggers", [one.name or one.type for one in config.triggers])
        )
        if needs := await asyncio.to_thread(needs_of, self.folder):
            told = [
                f"{one['name']} ({'given' if one['given'] else 'not given yet'})"
                for one in needs
            ]
            lines.append(f"It needs from the user: {', '.join(told)}")
        notes = [f"- {one}" for one in agent.config_notes]
        said = ["What KT could not use:", *notes] if notes else ["Nothing is wrong."]
        return "\n".join([*lines, "", *said])

    async def _lacks(self) -> str:
        """A line for the values the user has not given yet, or nothing."""
        needs = await asyncio.to_thread(needs_of, self.folder)
        lacking = ", ".join(one["name"] for one in needs if not one["given"])
        return _LACKS.format(names=lacking) if lacking else ""

    async def _trial_agent(self) -> Any:
        record = await self._raising.record()
        return self._raising.live(record.trial).agent

    async def offers(self, kind: str, words: str) -> str:
        return await asyncio.to_thread(offers, self._raising.workspace, kind, words)

    # ── trying ───────────────────────────────────────────────────

    async def say(self, text: str, *, fresh: bool) -> ToolResult:
        """Give the trial one message, and tell what it did and answered."""
        if (await self._raising.look())["trial"]["busy"]:
            return ToolResult(error=_IN_USE)
        tried = f"{found}\n\n" if (found := await self.tried()) else ""
        if fresh:
            await self._raising.start_over("trial")
        creature = await self._raising.open("trial")
        trial = (await self._raising.look())["trial"]
        if trial["fault"]:
            return ToolResult(
                error=f"{tried}KT cannot load the changed creature: {trial['fault']}"
            )
        if not trial["current"]:
            return ToolResult(error=tried + _IN_USE)
        result = await creature.inject_event(_asked(text))
        await self._raising.heard()
        lines = [f"{tried}[Now your message:]"] if tried else []
        lines += [f"[{_call(one)}]" for one in result.tool_calls]
        lines.append(result.text.strip() or "(it said nothing)")
        if not result.ok:
            lines.append(f"The turn ended with {result.status}: {result.error or ''}")
        if lacks := await self._lacks():
            lines.append(lacks)
        return ToolResult(output="\n".join(lines), exit_code=0 if result.ok else 1)

    async def use_tool(self, name: str, args: dict[str, Any]) -> ToolResult:
        """Call a tool of the creature's own code once, without a model."""
        config = await asyncio.to_thread(load_agent_config, self.folder)
        entry = next((one for one in config.tools if one.name == name), None)
        if entry is None or not entry.module:
            own = [one.name for one in config.tools if one.module]
            raise InvalidRequestError(
                f"The config has no own tool {name!r}. It has: {', '.join(own) or 'none'}"
            )
        works_in = (await self._raising.look())["trial"]["works_in"]
        result = await asyncio.to_thread(
            _use, self.folder, entry, args, Path(works_in), config.name
        )
        if result.error and (lacks := await self._lacks()):
            result.error = f"{result.error}\n{lacks}"
        return result

    async def work_in(self, folder: str) -> str:
        """Have the trial work in a folder of the user."""
        path = Path(folder.strip().strip("\"'")).expanduser()
        if not path.is_absolute():
            raise InvalidRequestError("folder is the whole path of a folder")
        await self._raising.work_in(str(path))
        return (
            f"The trial works in {path} from now on. What is in there is the user's: "
            "write no examples into it."
        )

    # ── its name ─────────────────────────────────────────────────

    async def rename(self, name: str, description: str) -> str:
        await self._raising.rename(name, description)
        return f"It is {name} now, in {self._shown()}/. Use that path from here on."

    # ── the guide ────────────────────────────────────────────────

    async def guide(self, at: str, words: str) -> str:
        if words:
            found, _best = await asyncio.to_thread(guide.search, guide.ENGLISH, words)
            return found
        name = at.strip("/").removeprefix("guide/")
        if not name or name == "guide":
            return await asyncio.to_thread(guide.contents, guide.ENGLISH)
        return await asyncio.to_thread(guide.read, guide.ENGLISH, name)


def _asked(text: str) -> TriggerEvent:
    """``text`` as a message of the user, which the page shows as sent by the keeper."""
    event = create_user_input_event(text, source=KEEPER)
    event.context[PENDING_ID_KEY] = new_pending_id()
    event.context[WAY] = {"name": KT, "by": KEEPER}
    return event


def _listed(what: str, names: list[str]) -> str:
    return f"{what}: {', '.join(sorted(names)) or 'none'}"


def _call(activity: Any) -> str:
    """One line for a tool call of a turn: what was called or how it ended."""
    return f"{activity.kind} {' '.join(activity.detail.split())}"[:RESULT_CHARS]


def _use(
    folder: Path, entry: Any, args: dict[str, Any], works_in: Path, name: str
) -> ToolResult:
    """Load the tool as the creature would and call it in an event loop of its own."""
    works_in.mkdir(parents=True, exist_ok=True)
    tool = ModuleLoader(folder).load_instance(
        entry.module, entry.class_name, entry.type, entry.options
    )
    context = ToolContext(agent_name=name, session=None, working_dir=works_in)
    return asyncio.run(tool.execute(args, context))


__all__ = ["DESK_KEY", "SECTION", "KeeperDesk"]
