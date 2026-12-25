"""What the tools of the keeper work with: the one creature or team it raises."""

import asyncio
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.incoming.pending import PENDING_ID_KEY, new_pending_id
from kohakuterrarium.core.incoming.ways import KT, WAY
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.modules.tool.base import ToolContext, ToolResult
from kohakuterrarium.studio.editors.creature_files import own_files
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.node.sessions.changing.rereading import is_at_work
from kohakuterrarium.studio.raising.keeper.offers import offers
from kohakuterrarium.studio.raising.needs import needs_of
from kohakuterrarium.studio.raising.record import ONE_AGAIN
from kohakuterrarium.studio.raising.team.recipe import recipe_file

DESK_KEY = "raising.keeper"
SECTION = "raising.keeper"
RESULT_CHARS = 600
# How long a try waits for the other creatures of a team to finish.
TEAM_SECONDS = 300.0
# How the record of the trial names the one that sent a message.
KEEPER = "keeper"


_TRIED = "[What the user tried with the creature since, and what it answered:]"
_WENT_BACK = (
    "[The user compared and went back to an earlier state of the creature, made for: "
    "{why}\nRead its files again before you change them.]"
)
_ONE_AGAIN = (
    "[The user raises one creature alone again, as it was before others were added. Those "
    "are out; their files are still in the workspace.]"
)
_SEVERAL = """

## One creature or several

One creature does most wishes. When it shall be able to do one thing more, give it a tool.
Add a creature with `add_creature` when the new work goes on at the same time as the
other, or when one shall not see what the other sees. Say so to the user in a sentence:
they can have one creature again with one press."""
_TEAM = """## The team you raise

Its recipe is `{recipe}`, and its creatures are:

{members}

The user tries them together; the first one is who they speak with unless they choose
another. A changed file reaches the creature it belongs to, and the others go on as they
are. `try_creature` waits until all have finished and tells what each did.

In the recipe an entry of `creatures` has `name`, `base_config` (the folder), `channels`
with `listen` and `can_send`, and `output_wiring` with the names of those that get its
answer at the end of every turn. `channels` beside it has a `description` for each. All
who listen in a channel read every message there. Write into the prompt of each what its
part is, from whom work comes and to whom its result goes, by name."""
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

    @property
    def may_have_teams(self) -> bool:
        """Whether it is a team, or the page can show one."""
        return self._raising.may_have_teams

    def section(self) -> str:
        """The part of the system prompt that says which creature it is (requires
        blocking)."""
        several = _SEVERAL if self.may_have_teams else ""
        if not self._is_team:
            return (
                "## The creature you raise\n\n"
                f"Its folder is `{self._shown()}/`; `config.yaml` is in there.{several}"
            )
        members = "\n".join(map(self._told, self._raising.files.rows()))
        recipe = self._shown(recipe_file(self.folder))
        return _TEAM.format(recipe=recipe, members=members or "- none yet") + several

    @property
    def _is_team(self) -> bool:
        return self._raising.files.team

    def _told(self, member: dict[str, str]) -> str:
        """A member of the team in one line, with where its files are."""
        if not member["creature"]:
            return f"- {member['name']}: {member['ref'] or 'written in the recipe'}"
        return f"- {member['name']}: `{self._shown(Path(member['folder']))}/`"

    def _shown(self, path: Path | None = None) -> str:
        path = path or self.folder
        try:
            return path.relative_to(self._raising.workspace).as_posix()
        except ValueError:
            return path.as_posix()

    async def keep(self, asked_for: str) -> None:
        """Keep its files as they are now, for the user to compare and take back."""
        await self._raising.keep_before(asked_for)

    async def opened(self) -> str:
        """What of the creature the page shows, "" for all of it."""
        return await self._raising.opened()

    async def went_back(self) -> str:
        """That the user went back to an earlier state of the creature, or nothing."""
        why = await self._raising.went_back()
        if why == ONE_AGAIN:
            return _ONE_AGAIN
        return _WENT_BACK.format(why=why) if why else ""

    async def tried(self) -> str:
        """What the user tried since the keeper last heard of the trial, or nothing."""
        said = _said(await self._raising.tried())
        return f"{_TRIED}\n{said}" if said else ""

    async def note_made(self) -> None:
        await self._raising.note_made()

    # ── looking ──────────────────────────────────────────────────

    async def look(self, creature: str = "") -> str:
        """Its files, what it can do with them, and what is wrong with them.

        Of a team all that and who is in it, or one of its creatures.
        """
        if self._is_team and not creature:
            return await self._look_at_team()
        files = self._raising.files
        folder = await asyncio.to_thread(files.folder_of, creature)
        lines = await self._files_in(folder)
        try:
            config = await asyncio.to_thread(files.config_of, creature)
        except KTError as exc:
            return "\n".join([*lines, "", f"KT cannot load it: {exc}"])
        await self._raising.open("trial")
        trial = (await self._raising.look())["trial"]
        if fault := trial["fault"]:
            return "\n".join([*lines, "", f"KT cannot load it: {fault}"])
        agent = await self._trial_agent(creature)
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
        if needs := await asyncio.to_thread(needs_of, [folder] if folder else []):
            lines.append(_needed(needs))
        notes = [f"- {one}" for one in agent.config_notes]
        said = ["What KT could not use:", *notes] if notes else ["Nothing is wrong."]
        return "\n".join([*lines, "", *said])

    async def _files_in(self, folder: Path | None) -> list[str]:
        if folder is None:
            return ["It is written in the recipe of the team."]
        files = await asyncio.to_thread(own_files, folder)
        names = [f"- {one.relative_to(folder).as_posix()}" for one in files]
        return [f"Files in {self._shown(folder)}/:", *names]

    async def _look_at_team(self) -> str:
        files = self._raising.files
        lines = await self._files_in(self.folder)
        lines += ["", "Its creatures:", *map(self._told, files.rows())]
        try:
            await self._raising.open("trial")
        except (KTError, OSError, ValueError) as exc:
            return "\n".join([*lines, "", f"KT cannot load it: {exc}"])
        trial = (await self._raising.look())["trial"]
        if fault := trial["fault"]:
            return "\n".join([*lines, "", f"KT cannot load it: {fault}"])
        apart = " (made for the trial)" if trial["apart"] else " (chosen by the user)"
        lines += ["", f"The trial works in: {trial['works_in']}{apart}"]
        if needs := await asyncio.to_thread(files.needs):
            lines.append(_needed(needs))
        members = self._raising.members((await self._raising.record()).trial)
        notes = [
            f"- {one.name}: {note}"
            for one in members
            for note in one.agent.config_notes
        ]
        said = ["What KT could not use:", *notes] if notes else ["Nothing is wrong."]
        return "\n".join([*lines, "", *said])

    async def _lacks(self) -> str:
        """A line for the values the user has not given yet, or nothing."""
        needs = await asyncio.to_thread(self._raising.files.needs)
        lacking = ", ".join(one["name"] for one in needs if not one["given"])
        return _LACKS.format(names=lacking) if lacking else ""

    async def _trial_agent(self, creature: str) -> Any:
        record = await self._raising.record()
        return self._raising.member(record.trial, creature).agent

    async def offers(self, kind: str, words: str) -> str:
        return await asyncio.to_thread(offers, self._raising.workspace, kind, words)

    # ── trying ───────────────────────────────────────────────────

    async def say(self, text: str, creature: str = "", *, fresh: bool) -> ToolResult:
        """Give the trial one message, and tell what it did and answered.

        In a team ``creature`` gets it, and what the others did is told too.
        """
        if (await self._raising.look())["trial"]["busy"]:
            return ToolResult(error=_IN_USE)
        tried = f"{found}\n\n" if (found := await self.tried()) else ""
        if fresh:
            await self._raising.start_over("trial")
        await self._raising.open("trial")
        trial = (await self._raising.look())["trial"]
        if trial["fault"]:
            return ToolResult(
                error=f"{tried}KT cannot load the changed creature: {trial['fault']}"
            )
        if not trial["current"]:
            return ToolResult(error=tried + _IN_USE)
        path = (await self._raising.record()).trial
        told = self._raising.member(path, creature)
        result = await told.inject_event(_asked(text))
        others = await self._others(path, told.name) if self._is_team else []
        await self._raising.heard()
        lines = [f"{tried}[Now your message:]"] if tried else []
        lines += [f"[{_call(one)}]" for one in result.tool_calls]
        lines.append(result.text.strip() or "(it said nothing)")
        if not result.ok:
            lines.append(f"The turn ended with {result.status}: {result.error or ''}")
        lines += others
        if lacks := await self._lacks():
            lines.append(lacks)
        return ToolResult(output="\n".join(lines), exit_code=0 if result.ok else 1)

    async def _others(self, path: str, first: str) -> list[str]:
        """What the team did after the one named ``first`` answered, once all are done."""
        until = time.monotonic() + TEAM_SECONDS
        quiet = 0
        while quiet < 2 and time.monotonic() < until:
            await asyncio.sleep(0.2)
            quiet = 0 if self._raising.works(path) else quiet + 1
            if self._raising.asking(path):
                break
        said = _said(await self._raising.tried(), but_first_of=first)
        lines = ["", "[What the others did:]", said] if said else []
        for one in self._raising.members(path):
            if one in self._raising.asking(path):
                lines.append(f"[{one.name} waits for an answer of the user.]")
            elif is_at_work(one):
                lines.append(f"[{one.name} is still at work.]")
        return lines

    async def use_tool(
        self, name: str, args: dict[str, Any], creature: str = ""
    ) -> ToolResult:
        """Call a tool of the creature's own code once, without a model."""
        config = await asyncio.to_thread(self._raising.files.config_of, creature)
        entry = next((one for one in config.tools if one.name == name), None)
        if entry is None or not entry.module:
            own = [one.name for one in config.tools if one.module]
            raise InvalidRequestError(
                f"The config has no own tool {name!r}. It has: {', '.join(own) or 'none'}"
            )
        works_in = (await self._raising.look())["trial"]["works_in"]
        result = await asyncio.to_thread(
            _use, config.agent_path, entry, args, Path(works_in), config.name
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

    # ── its name, and who is in it ───────────────────────────────

    async def rename(self, name: str, description: str, creature: str = "") -> str:
        member = creature if self._is_team else ""
        await self._raising.rename(name, description, member)
        folder: Path | None = self.folder
        if member:
            folder = await asyncio.to_thread(self._raising.files.folder_of, name)
        if folder is None:
            return f"It is {name} now."
        where = f"in {self._shown(folder)}/. Use that path from here on"
        return f"It is {name} now, {where}."

    async def add(
        self, name: str, description: str, uses: str, channels: list[str]
    ) -> str:
        await self._raising.add_creature(name, description, uses, channels)
        members = await asyncio.to_thread(self._raising.files.rows)
        return "\n".join(
            [
                f"{name} is in the team. Its recipe: {self._shown()}/terrarium.yaml.",
                *map(self._told, members),
                "Write who the new one is and what it does, and tell the others of it.",
            ]
        )

    async def remove(self, name: str) -> str:
        await self._raising.remove_creature(name)
        if not self._is_team:
            return f"{name} is out. You raise one creature again, in {self._shown()}/."
        return f"{name} is out of the team; its files are still in the workspace."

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


def _said(rows: list[dict[str, Any]], but_first_of: str = "") -> str:
    """Exchanges with the trial, in a team by who had them; without the first one of
    ``but_first_of``, whose answer is told already."""
    lines, last = [], None
    for one in rows:
        if but_first_of and one["creature"] == but_first_of:
            but_first_of = ""
            continue
        if one["creature"] != last and one["creature"]:
            lines.append(f"{one['creature']}:")
        last = one["creature"]
        lines += [f"> {one['user']}", one["reply"] or "(it said nothing)", ""]
    return "\n".join(lines).strip()


def _needed(needs: list[dict[str, Any]]) -> str:
    told = [
        f"{one['name']} ({'given' if one['given'] else 'not given yet'})"
        for one in needs
    ]
    return f"It needs from the user: {', '.join(told)}"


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
