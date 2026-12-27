"""The hands of a creature that works at another place: its tools, files and commands."""

import asyncio
import hashlib
import math
import re
import time
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.builtins.tools.media.image_inputs import local_file
from kohakuterrarium.core.tools.output import CUT_THERE, cut_error, most_output
from kohakuterrarium.core.tools.output_size import output_size
from kohakuterrarium.errors import KTError
from kohakuterrarium.hypha.carrying import (
    THERE_CALLS,
    CarriedFiles,
    folder_for,
    safe_name,
)
from kohakuterrarium.hypha.errors import LineError, LineLostError
from kohakuterrarium.hypha.link import Link, LinkStream
from kohakuterrarium.hypha.media import look_here
from kohakuterrarium.hypha.mirror import LeftThere, Mirror
from kohakuterrarium.hypha.place import Place
from kohakuterrarium.hypha.pool import CONNECTED, LOST, OFF, Lead, lead_to
from kohakuterrarium.hypha.project import ProjectCopy
from kohakuterrarium.hypha.reads import ReadsThere
from kohakuterrarium.hypha.saved import not_open, open_to_accounts
from kohakuterrarium.hypha.web import transport_of
from kohakuterrarium.hypha.works import (
    HERE,
    THERE,
    WITH_FILES,
    package_of,
    runs,
    silent,
)
from kohakuterrarium.llm.message import TextPart, content_part_from_dict
from kohakuterrarium.llm.room import current_room
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.tool.base import DefaultTimeout, Tool, ToolResult
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.guard import note_outside
from kohakuterrarium.utils.logging import get_logger

sandbox = deferred_module("kohakuterrarium.builtins.plugins.sandbox.plugin")

logger = get_logger(__name__)

THERE_STATE = "kohakuterrarium.hypha.there.state"
CONNECT_S = 20.0
# What is no path although it stands where one may: an address, or a name such as ``img:3``.
_HANDLE = re.compile(r"(?!file:)[a-z][\w+.-]+:", re.IGNORECASE)
# Arguments that name a picture by its path or by something else.
_PICTURES = frozenset({"referenced_image_paths", "image_url", "input_image"})
# How old the copy of the project's instructions may be before a call looks again.
FOLLOW_S = 30.0
# Room for the note that stands in a text which was cut over there.
_NOTE = 2000


class ToolIsOffError(PluginBlockError):
    """A tool that is about the computer KT runs on, asked for by a creature that works
    elsewhere."""


class _Reader:
    """Who has read something there: the creature or one of its sub-agents."""

    def __init__(self, who: str) -> None:
        self.who = who
        self.rows: dict[str, list[Any]] = {}

    def take(self, rows: list[list[Any]]) -> None:
        self.rows.update((row[0], row) for row in rows)


class Hands(CarriedFiles):
    """What an executor asks instead of this computer.

    ``place`` says where. Every call needs the line; without one it is refused and
    nothing runs here.
    """

    def __init__(
        self,
        place: Place,
        who: str,
        *,
        packages_too: bool = False,
        account: str = "",
        limited: bool = False,
        closed: bool = False,
    ) -> None:
        self.place = place
        self.who = who
        self._account = account
        # Of an account that works only where the administrator lets it, and whether this
        # place was closed to it when it was last asked for.
        self._limited, self.closed = limited, closed
        # The one switch of the user for tools that say no word of their own.
        self.packages_too = packages_too
        self.project = ProjectCopy(folder_for(place, account))
        self.reads = ReadsThere()
        self.on_change: Callable[[], None] | None = None
        # Hears that the instructions or skills of the project there have changed.
        self.on_project: Callable[[], None] | None = None
        # Hears once what the other computer is, for the prompt.
        self.on_known: Callable[[], None] | None = None
        self._followed_at = -math.inf
        # The copies of files of there, and what each is a copy of.
        self._init_files()
        self._lead: Lead | None = None
        self._readers: WeakKeyDictionary[Any, _Reader] = WeakKeyDictionary()
        self._met: WeakKeyDictionary[Link, set[str]] = WeakKeyDictionary()
        self._children = 0
        self._home = ""
        self.about: dict[str, Any] = {}

    # -- the line ---------------------------------------------------------

    @property
    def lead(self) -> Lead:
        """The line to the place, shared with others who work there."""
        if self._lead is None:
            self._lead = lead_to(self.place, self._account)
            self._lead.join(self, self._heard)
        return self._lead

    def _heard(self, lead: Lead) -> None:
        if self.on_change is not None:
            self.on_change()

    async def link(self) -> Link:
        """The open line, tried once when it is not; raises ``LineError``."""
        self._loop = asyncio.get_running_loop()
        await self._ask_whether_open()
        try:
            link = await asyncio.wait_for(self.lead.get(), CONNECT_S)
        except asyncio.TimeoutError:
            raise LineError(
                f"{self.place.label} did not answer within {CONNECT_S:g} s", "no_answer"
            ) from None
        if link not in self._met:
            self._met[link] = set()
            is_new, self.about = not self.about, link.about
            self._home = str(link.about.get("home") or "")
            await self._follow_project()
            if is_new and self.on_known is not None:
                self.on_known()
            if self.on_change is not None:
                self.on_change()
        return link

    async def _ask_whether_open(self) -> None:
        """Raise when the place is closed to the account by now."""
        if not self._limited:
            return
        closed = not await asyncio.to_thread(open_to_accounts, self.place)
        is_new, self.closed = closed != self.closed, closed
        if is_new and self.on_change is not None:
            self.on_change()
        if closed:
            raise self._not_open()

    def _not_open(self) -> LineError:
        return LineError(not_open(self.place), "not_open", host=self.place.label)

    async def _follow_project(self) -> None:
        """Have here what KT reads of the project there; without it the work goes on."""
        self._followed_at = time.monotonic()
        try:
            if await self.project.follow(self) and self.on_project is not None:
                self.on_project()
        except (KTError, OSError, ValueError) as error:
            logger.warning("The project there was not read", error=str(error))

    async def connect(self) -> None:
        """Open the line now, whatever failed a moment ago."""
        await self._ask_whether_open()
        await asyncio.wait_for(self.lead.again(), CONNECT_S * 3)
        await self.link()

    def close(self) -> None:
        """The creature ends; the line stays for others."""
        if self._lead is not None:
            link, lead = self._lead.link, self._lead
            if link is not None and link.alive:
                for who in self._met.get(link, ()):
                    link.start(_quietly(link, f"{THERE_STATE}:forget", who))
            self._lead = None
            lead.leave(self, self._heard)

    # -- the folder -------------------------------------------------------

    @property
    def folder(self) -> str:
        """The folder there as a path of there, ``~`` until the home is known."""
        named = self.place.folder
        if named.startswith("/"):
            return named
        rest = named.removeprefix("~").strip("/")
        base = self._home or "~"
        return f"{base.rstrip('/')}/{rest}" if rest else base

    def to_dict(self) -> dict[str, Any]:
        """Where the creature works and how the line is, for clients."""
        lead = self._lead
        line = lead.to_dict() if lead else {"state": OFF, "reason": None}
        if self.closed:
            line = {"state": LOST, "reason": self._not_open().payload()}
        return {
            "text": self.place.text,
            "written": self.place.written,
            "base": self.place.base,
            "kind": self.place.kind,
            "label": self.place.label,
            "folder": self.folder,
            "packages": self.packages_too,
            "system": self.about.get("system", ""),
            "host": self.about.get("host", ""),
            **line,
        }

    # -- asking -----------------------------------------------------------

    async def ask(self, do: str, **given: Any) -> Any:
        """Run a function of KT there; see :meth:`Link.ask`."""
        return await (await self.link()).ask(do, **given)

    async def stream(self, do: str, **given: Any) -> LinkStream:
        """Open a stream to a function of KT there."""
        return await (await self.link()).stream(do, **given)

    async def environment(self) -> dict[str, str]:
        """The environment that commands get there, as people may see it."""
        return await self.ask("kohakuterrarium.utils.process.shown_env:shown_env")

    def transport(self) -> Any:
        """The transport of an ``httpx`` client whose requests go out over there."""
        return transport_of(self)

    def _reader(self, state: Any) -> _Reader:
        """Who asks: each record of reads is one reader."""
        if state is None or state is self.reads:
            state = self.reads
        found = self._readers.get(state)
        if found is None:
            number, self._children = self._children, self._children + 1
            found = _Reader(f"{self.who}/{number}" if number else self.who)
            self._readers[state] = found
        return found

    async def _known(self, link: Link, reader: _Reader) -> None:
        """Tell a new hand what ``reader`` had read before."""
        met = self._met.setdefault(link, set())
        if reader.who in met:
            return
        met.add(reader.who)
        main = self._readers.get(self.reads) is reader
        rows = self.reads.rows() if main else list(reader.rows.values())
        if rows:
            await link.ask(f"{THERE_STATE}:remember", who=reader.who, rows=rows)

    def _took(self, reader: _Reader, rows: list[list[Any]] | None) -> None:
        if not rows:
            return
        reader.take(rows)
        if self._readers.get(self.reads) is reader:
            self.reads.take(rows)

    # -- tools --------------------------------------------------------------

    def runs(self, tool: Tool) -> str:
        """Where ``tool`` runs; empty when it is off."""
        where = runs(tool, self.packages_too)
        return "" if self.closed and where == THERE else where

    def off(self, tools: list[Any]) -> list[str]:
        """The names of the ``tools`` that are off at this place."""
        return sorted(one.tool_name for one in tools if not self.runs(one))

    def undecided(self, tools: list[Any]) -> list[str]:
        """Those that the one switch is about."""
        return silent(tools)

    def run_of(self, tool: Tool, run: Callable[..., Any]) -> Callable[..., Any]:
        """What runs ``tool``: there, here by ``run``, or nothing at all."""
        match self.runs(tool):
            case "there":
                return partial(self._over_there, tool)
            case "here":
                return partial(self._here, tool, run)
            case "here_with_files":
                return partial(self._with_files, tool, run)
        return partial(self._refuse, tool)

    async def _refuse(self, tool: Tool, args: dict, context: Any = None) -> ToolResult:
        if self.closed:
            raise ToolIsOffError(not_open(self.place))
        raise ToolIsOffError(
            f"'{tool.tool_name}' is about the computer KT runs on, and this creature "
            f"works on {self.place.label}. Use another way."
        )

    async def _here(
        self, tool: Tool, run: Callable[..., Any], args: dict, context: Any = None
    ) -> ToolResult:
        result = await run(args, context=context)
        await self._keep_whole(tool, result, context)
        return result

    async def made_there(self, text: str, store: Any) -> str:
        """``text`` with each file of the session that it names brought there, so that
        the creature's other tools can take it."""
        folder = getattr(store, "artifacts_dir", None)
        if folder is None or Path(folder).as_posix() not in text:
            return text
        kept = Path(folder).resolve()
        for found in re.findall(re.escape(Path(folder).as_posix()) + r"/[^\n]+", text):
            path = await asyncio.to_thread(Path(found).resolve)
            if not path.is_relative_to(kept) or not path.is_file():
                continue
            data = await asyncio.to_thread(path.read_bytes)
            mark = hashlib.sha256(data).hexdigest()[:12]
            there = await self.put_kept(f"made/{mark}/{safe_name(path.name)}", data)
            text = text.replace(found, there)
        return text

    async def _with_files(
        self, tool: Tool, run: Callable[..., Any], args: dict, context: Any = None
    ) -> ToolResult:
        """Run a tool here on copies of the files it reads, and bring back what it
        writes."""
        declared = dict(getattr(tool, "path_arguments", None) or {})
        declared.update({name: "read" for name in _PICTURES if name in args})
        args, names, written = dict(args), {}, []
        for name, how in declared.items():
            named = args.get(name)
            several = isinstance(named, (list, tuple))
            paths = []
            for one in named if several else [named]:
                if name in _PICTURES:
                    one = local_file(one) or one
                    is_path = bool(local_file(one))
                else:
                    is_path = isinstance(one, str) and bool(one.strip())
                    is_path = is_path and not _HANDLE.match(one)
                if not is_path:
                    paths.append(one)
                    continue
                if how == "write":
                    copy = self._scratch(one)
                    written.append((copy, one))
                else:
                    copy = await self.brought(one, context)
                names[str(copy)] = one
                if guard := getattr(context, "path_guard", None):
                    guard.allow_session_path(copy)
                paths.append(str(copy))
            if named is not None:
                args[name] = paths if several else paths[0]
        result = await run(args, context=context)
        for copy, there in written:
            if copy.is_file():
                await self.put(copy, await self.resolved(there, context))
        result.output = _renamed(result.output, names)
        result.error = _renamed(result.error, names)
        result.metadata = _renamed(result.metadata, names)
        await self._keep_whole(tool, result, context)
        return result

    async def _over_there(
        self, tool: Any, args: dict, context: Any = None
    ) -> ToolResult:
        link = await self._line_for(tool)
        reader = self._reader(context.file_read_state if context else None)
        await self._known(link, reader)
        mirror = Mirror(tool.tool_name, context)
        mirror.left = partial(self._left, link, context)
        config = asdict(tool.config)
        config.pop("request_replay", None)
        config["max_output"] = limit = int(most_output(tool))
        guard = getattr(context, "path_guard", None)
        looks_at = (
            next(iter(tool.path_arguments), "") if tool.tool_name == "read" else ""
        )
        keep = True
        try:
            answer = await link.ask(
                f"{THERE_CALLS}:run_tool",
                tell=mirror.hear,
                tool=_target(tool),
                config=config,
                made_with=getattr(tool, "made_with", None),
                default_timeout=isinstance(tool.config.timeout, DefaultTimeout),
                limit=limit,
                args=args,
                who=reader.who,
                folder=self.place.folder,
                guard=getattr(guard, "mode", "warn"),
                open_ended=bool(getattr(context, "open_ended", False)),
                name=getattr(context, "agent_name", ""),
                subagent=getattr(context, "subagent", ""),
                job_id=getattr(context, "job_id", ""),
                room=current_room().tokens,
                sandbox=self.boxes(context),
                looks_at=looks_at,
            )
            keep = bool(answer.get("cut"))
        except LineLostError as lost:
            raise LineLostError(
                f"The line to {self.place.label} was lost while this ran: "
                f"{str(lost).rstrip('.')}. How far it came is not known; look before "
                "you do it again.",
                lost.code,
            ) from lost
        finally:
            mirror.end(keep=keep)
        for note in answer.get("notes") or ():
            note_outside(note)
        if "blocked" in answer:
            raise PluginBlockError(answer["blocked"])
        if looks_at and "media" in answer:
            return await look_here(self, tool, args, context, answer["media"])
        self._took(reader, answer.get("reads"))
        if time.monotonic() - self._followed_at > FOLLOW_S:
            self._followed_at = time.monotonic()
            link.start(self._follow_project())
        return _result(answer, tool, limit, self.place.base)

    async def _line_for(self, tool: Any) -> Link:
        """The line with everything ``tool`` needs there."""
        try:
            link = await self.link()
        except LineError as error:
            raise LineError(
                f"There is no line to {self.place.label}, so '{tool.tool_name}' did not "
                f"run, there or here: {error}",
                error.code,
                do=error.do,
            ) from error
        if package := package_of(tool):
            link.let_travel(package)
        return link

    def _left(self, link: Link, context: Any, number: int, command: str) -> None:
        report = getattr(context, "report_left", None)
        if report is not None:
            report(command, LeftThere(link, number))

    async def _keep_whole(self, tool: Tool, result: ToolResult, context: Any) -> None:
        """Put a long text of a tool that ran here where the creature can search it."""
        text, limit = result.output, most_output(tool)
        if not isinstance(text, str) or limit <= 0 or output_size(text, limit) <= limit:
            return
        try:
            data = text.encode("utf-8", "replace")
            name = (
                f"output/{tool.tool_name}_{hashlib.sha256(data).hexdigest()[:12]}.log"
            )
            path = await self.put_kept(name, data, context)
        except (KTError, OSError) as error:
            logger.warning("Could not keep the whole output", error=str(error))
            return
        result.metadata = {**(result.metadata or {}), "raw_output_path": path}

    def boxes(self, context: Any) -> list[dict[str, Any]]:
        """The options of the sandboxes that hold a call; they are checked there."""
        agent = getattr(context, "agent", None)
        managers = (getattr(agent, "plugins", None), getattr(context, "plugins", None))
        found: list[dict[str, Any]] = []
        for manager in managers:
            box = manager.active("sandbox") if manager is not None else None
            if isinstance(box, sandbox.SandboxPlugin) and box.holds:
                if box.options not in found:
                    found.append(dict(box.options))
        return found


async def _quietly(link: Link, do: str, who: str) -> None:
    try:
        await link.ask(do, who=who)
    except Exception as error:  # noqa: BLE001 - it ends with the line anyway
        logger.debug("A creature was not forgotten there", error=str(error))


def _target(tool: Any) -> str:
    """Where the other side finds a tool: its class, or the function it was made of."""
    made_of = getattr(tool, "function", None) or type(tool)
    return f"{made_of.__module__}:{made_of.__qualname__}"


def _renamed(value: Any, names: dict[str, str]) -> Any:
    """``value`` with the paths of there instead of those of copies."""
    if isinstance(value, dict):
        return {key: _renamed(one, names) for key, one in value.items()}
    if isinstance(value, list):
        return [_renamed(one, names) for one in value]
    if isinstance(value, TextPart):
        return TextPart(text=_renamed(value.text, names))
    if not isinstance(value, str) or value.startswith("data:"):
        return value
    text = value
    for copy, there in names.items():
        text = text.replace(copy, there).replace(copy.replace("\\", "/"), there)
    return text


def _result(answer: dict[str, Any], tool: Any, limit: int, base: str) -> ToolResult:
    """A new result of KT from the data that ``received.py`` let through."""
    output, metadata = answer.get("output") or "", {}
    if isinstance(output, list):
        output = [part for one in output if (part := content_part_from_dict(one))]
    elif (cut := answer.get("cut")) and cut["truncated"]:
        # Its own note stands behind what was cut there; anything longer is cut here.
        if limit <= 0 or output_size(output, limit) <= limit + _NOTE:
            metadata[CUT_THERE] = cut
    said = answer.get("metadata") or {}
    if "change" in said:
        # Of a file over there, and never to be taken for one of here.
        metadata["change"] = {**said["change"], "at": base}
    if said.get("refused"):
        metadata["refused"] = True
    error = answer.get("error")
    return ToolResult(
        output=output,
        exit_code=answer.get("exit_code"),
        error=None if error is None else cut_error(error, tool),
        metadata=metadata,
    )


__all__ = [
    "CONNECTED",
    "HERE",
    "Hands",
    "THERE",
    "ToolIsOffError",
    "WITH_FILES",
    "folder_for",
]
