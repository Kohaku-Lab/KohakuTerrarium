"""The hands of a creature that works at another place: its tools, files and commands."""

import asyncio
import base64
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
from kohakuterrarium.core.tools.output import most_output
from kohakuterrarium.core.tools.output_size import output_size
from kohakuterrarium.errors import KTError
from kohakuterrarium.hypha.errors import LineError, LineLostError
from kohakuterrarium.hypha.link import Link, LinkStream
from kohakuterrarium.hypha.media import look_here
from kohakuterrarium.hypha.mirror import LeftThere, Mirror
from kohakuterrarium.hypha.place import Place
from kohakuterrarium.hypha.pool import CONNECTED, Lead, lead_to
from kohakuterrarium.hypha.project import ProjectCopy, folder_files
from kohakuterrarium.hypha.reads import ReadsThere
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
from kohakuterrarium.utils.config_dir import config_subdir
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.file.guard import note_outside
from kohakuterrarium.utils.logging import get_logger

sandbox = deferred_module("kohakuterrarium.builtins.plugins.sandbox.plugin")

logger = get_logger(__name__)

THERE_CALLS = "kohakuterrarium.hypha.there.calls"
THERE_FILES = "kohakuterrarium.hypha.there.files"
THERE_STATE = "kohakuterrarium.hypha.there.state"
CONNECT_S = 20.0
PIECE = 256 * 1024
# Arguments that name a picture by its path or by something else.
_PICTURES = frozenset({"referenced_image_paths", "image_url", "input_image"})
# Pieces that are on the way together.
AT_ONCE = 8
MAX_FETCHED = 512 * 1024 * 1024
# How old the copy of the project's instructions may be before a call looks again.
FOLLOW_S = 30.0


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


class Hands:
    """What an executor asks instead of this computer.

    ``place`` says where. Every call needs the line; without one it is refused and
    nothing runs here.
    """

    def __init__(self, place: Place, who: str, *, packages_too: bool = False) -> None:
        self.place = place
        self.who = who
        # The one switch of the user for tools that say no word of their own.
        self.packages_too = packages_too
        self.project = ProjectCopy(folder_for(place))
        self.reads = ReadsThere()
        self.on_change: Callable[[], None] | None = None
        # Hears that the instructions or skills of the project there have changed.
        self.on_project: Callable[[], None] | None = None
        self._followed_at = -math.inf
        # The copies of files of there, and what each is a copy of.
        self._copies: dict[str, str] = {}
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
            self._lead = lead_to(self.place)
            self._lead.join(self, self._heard)
        return self._lead

    def _heard(self, lead: Lead) -> None:
        if self.on_change is not None:
            self.on_change()

    async def link(self) -> Link:
        """The open line, tried once when it is not; raises ``LineError``."""
        self._loop = asyncio.get_running_loop()
        try:
            link = await asyncio.wait_for(self.lead.get(), CONNECT_S)
        except asyncio.TimeoutError:
            raise LineError(
                f"{self.place.label} did not answer within {CONNECT_S:g} s", "no_answer"
            ) from None
        if link not in self._met:
            self._met[link] = set()
            self.about = link.about
            self._home = str(link.about.get("home") or "")
            await self._follow_project()
            if self.on_change is not None:
                self.on_change()
        return link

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
        await asyncio.wait_for(self.lead.again(), CONNECT_S * 3)
        await self.link()

    def close(self) -> None:
        """The creature ends; the line stays for others."""
        if self._lead is not None:
            link, lead = self._lead.link, self._lead
            if link is not None and link.alive:
                for who in self._met.get(link, ()):
                    asyncio.ensure_future(_quietly(link, f"{THERE_STATE}:forget", who))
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
        return {
            "text": self.place.text,
            "base": self.place.base,
            "kind": self.place.kind,
            "label": self.place.label,
            "folder": self.folder,
            "packages": self.packages_too,
            "system": self.about.get("system", ""),
            "host": self.about.get("host", ""),
            **(lead.to_dict() if lead else {"state": "off", "reason": None}),
        }

    # -- asking -----------------------------------------------------------

    async def ask(self, do: str, **given: Any) -> Any:
        """Run a function of KT there; see :meth:`Link.ask`."""
        return await (await self.link()).ask(do, **given)

    async def stream(self, do: str, **given: Any) -> LinkStream:
        """Open a stream to a function of KT there."""
        return await (await self.link()).stream(do, **given)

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
        return runs(tool, self.packages_too)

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
        for found in re.findall(re.escape(Path(folder).as_posix()) + r"/[^\n]+", text):
            path = Path(found)
            if not await asyncio.to_thread(path.is_file):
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
                f"The line to {self.place.label} was lost while this ran: {lost}. How "
                "far it came is not known; look before you do it again.",
                lost.code,
            ) from lost
        finally:
            mirror.end(keep=keep)
        for note in answer.get("notes") or ():
            note_outside(note)
        if "blocked" in answer:
            raise PluginBlockError(answer["blocked"])
        if "media" in answer:
            return await look_here(self, tool, args, context, answer["media"])
        self._took(reader, answer.get("reads"))
        if time.monotonic() - self._followed_at > FOLLOW_S:
            self._followed_at = time.monotonic()
            link.start(self._follow_project())
        return _result(answer)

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

    # -- files ------------------------------------------------------------

    async def resolved(self, path: str, context: Any = None) -> str:
        """What ``path`` of the creature is there; raises where it may not go."""
        reader = self._reader(getattr(context, "file_read_state", None))
        return await self.ask(
            f"{THERE_CALLS}:resolved",
            who=reader.who,
            folder=self.place.folder,
            path=path,
            sandbox=self.boxes(context),
        )

    async def facts(self, path: str) -> dict[str, Any]:
        """Whether a full path of there is a file or folder, its size and its time."""
        return await self.ask(f"{THERE_FILES}:facts", path=path)

    async def fetch(self, path: str, most: int = MAX_FETCHED) -> bytes:
        """The bytes of a file there, by its full path."""
        facts = await self.facts(path)
        if not facts["exists"]:
            raise FileNotFoundError(f"File not found: {path}")
        if not facts["is_file"]:
            raise IsADirectoryError(f"Not a file: {path}")
        size = facts["size"]
        if size > most:
            raise ValueError(f"The file is too large to bring here: {size} bytes")
        link, room = await self.link(), asyncio.Semaphore(AT_ONCE)

        async def piece(at: int) -> bytes:
            async with room:
                return await link.ask(
                    f"{THERE_FILES}:piece", path=path, at=at, size=PIECE
                )

        return b"".join(await asyncio.gather(*map(piece, range(0, size, PIECE))))

    async def brought(self, path: str, context: Any = None) -> Path:
        """A copy here of a file that the creature named, for a tool that runs here."""
        there = await self.resolved(path, context)
        data = await self.fetch(there)
        return await asyncio.to_thread(self._copy, there, data)

    def _copy(self, there: str, data: bytes) -> Path:
        """Keep bytes of there under the last part of their name (blocking).

        A file has one place here, so that a changed one is known as the same.
        """
        digest = hashlib.sha256(f"{self.place.base}\0{there}".encode()).hexdigest()
        target = self._brought_folder(digest[:16]) / safe_name(there)
        self._copies[str(target)] = there
        if not target.is_file() or target.read_bytes() != data:
            part = target.with_name(f"{target.name}.part")
            part.write_bytes(data)
            replace_file(part, target)
        return target

    def brought_now(self, path: str, context: Any = None) -> Path:
        """:meth:`brought` for a thread, which waits; a copy that is here is given back."""
        if path in self._copies:
            return Path(path)
        bringing = self.brought(path, context)
        return asyncio.run_coroutine_threadsafe(bringing, self._loop).result()

    def beside_now(self, copy: Path, name: str, context: Any = None) -> Path:
        """The file ``name`` that a copied file names: beside it, or in the folder."""
        there = self._copies.get(str(copy), "")
        if there and not name.startswith("/"):
            try:
                beside = f"{there.rpartition('/')[0]}/{name}"
                return self.brought_now(beside, context)
            except (OSError, ValueError):
                pass
        return self.brought_now(name, context)

    def _scratch(self, there: str) -> Path:
        digest = hashlib.sha256(f"{self.who}\0{there}".encode()).hexdigest()[:16]
        target = self._brought_folder(digest) / safe_name(there)
        target.unlink(missing_ok=True)
        return target

    def _brought_folder(self, name: str) -> Path:
        return config_subdir("hypha", "brought", name)

    async def put(self, source: Path | bytes, there: str) -> dict[str, Any]:
        """Write a file of here to a full path there."""
        data = source
        if isinstance(source, Path):
            data = await asyncio.to_thread(source.read_bytes)
        return await self._pieces(f"{THERE_FILES}:write_piece", data, path=there)

    async def put_kept(self, name: str, data: bytes, context: Any = None) -> str:
        """Put a file into KT's own folder there, for the creature to read; its path."""
        digest = hashlib.sha256(data).hexdigest()
        path = await self._pieces(
            f"{THERE_FILES}:put_piece", data, name=name, digest=digest
        )
        reader = self._reader(getattr(context, "file_read_state", None))
        await self.ask(f"{THERE_FILES}:allow", who=reader.who, path=path)
        return path

    async def put_given(self, path: Path) -> str:
        """Put a file that the user gave there, for the creature to open; its path."""
        data = await asyncio.to_thread(path.read_bytes)
        mark = hashlib.sha256(data).hexdigest()[:16]
        return await self.put_kept(f"given/{mark}/{safe_name(path.name)}", data)

    def given_now(self, path: Path) -> str:
        """:meth:`put_given` for a thread, which waits."""
        giving = self.put_given(path)
        return asyncio.run_coroutine_threadsafe(giving, self._loop).result()

    async def _pieces(self, do: str, data: bytes, **given: Any) -> Any:
        """Send ``data`` in pieces, one after the other; what the last one gives."""
        link, done = await self.link(), None
        for at in range(0, max(len(data), 1), PIECE):
            last = at + PIECE >= len(data)
            done = await link.ask(
                do, data=data[at : at + PIECE], at=at, last=last, **given
            )
            if done:
                return done
        return done

    async def folder_there(self, folder: Path) -> str:
        """Where a skill of here lies there, brought first when it is not of there."""
        if there := self.project.there(folder, self.folder):
            return there
        name = f"skills/{safe_name(str(folder))}"
        mark, files = await asyncio.to_thread(folder_files, folder)
        home = ""
        for path, data in files.items():
            home = await self.put_kept(f"{name}-{mark}/{path}", data)
            home = home.removesuffix(f"/{path}")
        return home

    async def diff(self, against: str, of: str) -> tuple[str, bytes]:
        """The branch and the whole diff of the folder there, as ``git diff`` gives it."""
        found = await self.ask(
            "kohakuterrarium.hypha.there.git:diff",
            folder=self.place.folder,
            against=against,
            of=of,
        )
        return found["branch"], base64.b64decode(found["data"])

    async def saw(self, path: str, context: Any = None) -> None:
        """Note that the creature has seen a file which KT opened for it."""
        reader = self._reader(getattr(context, "file_read_state", None))
        rows = await self.ask(f"{THERE_FILES}:mark_read", who=reader.who, path=path)
        self._took(reader, rows)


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


def _result(answer: dict[str, Any]) -> ToolResult:
    """What came over the line, as the result of a tool."""
    output = answer.get("output") or ""
    if isinstance(output, list):
        output = [part for one in output if (part := content_part_from_dict(one))]
    metadata = dict(answer.get("metadata") or {})
    if isinstance(answer.get("cut"), dict):
        metadata["cut_there"] = answer["cut"]
    return ToolResult(
        output=output,
        exit_code=answer.get("exit_code"),
        error=answer.get("error"),
        metadata=metadata,
    )


def safe_name(path: str) -> str:
    """The last part of a path of there, as a name that every system takes."""
    last = path.replace("\\", "/").rstrip("/").rpartition("/")[2]
    kept = "".join(c if c.isalnum() or c in "._- " else "_" for c in last)
    return kept.strip(" .")[-120:] or "file"


def folder_for(place: Place) -> Path:
    """The folder of KT's own that stands here for ``place``, named as people call it."""
    digest = hashlib.sha256(place.text.encode()).hexdigest()[:8]
    return config_subdir("hypha", "places", digest, safe_name(place.label))


__all__ = [
    "CONNECTED",
    "HERE",
    "Hands",
    "THERE",
    "ToolIsOffError",
    "WITH_FILES",
    "folder_for",
    "safe_name",
]
