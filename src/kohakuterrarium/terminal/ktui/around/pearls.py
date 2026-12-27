"""Pearls (``/pearls``): what the creatures of all sessions made, found by its name or text,
opened here or in the browser, with its versions."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from kohakutui.ui import Code, Component, Confirm, Image, Markdown, Picker

from kohakuterrarium.errors import KTError
from kohakuterrarium.terminal.ktui.around.gems.telling import when
from kohakuterrarium.terminal.ktui.around.kt import named
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import one_line, size_text
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.palette.rank import found
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.servers import shown_name
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

change_pearl_of = deferred(
    "kohakuterrarium.studio.sessions.pearls.changing:change_pearl_of"
)
delete_pearl_of = deferred(
    "kohakuterrarium.studio.sessions.pearls.deletion:delete_pearl_of"
)

logger = get_logger(__name__)

PEARLS = "/api/pearls"
LISTED = 200
PAUSE_SECONDS = 0.2
KINDS = {
    "page": ("Page", "▣"),
    "doc": ("Document", "≡"),
    "code": ("Code", "‹"),
    "image": ("Image", "▨"),
    "video": ("Video", "▷"),
}
CHANGES = {
    "made": "First version",
    "changed": "Changed",
    "edited": "Changed",
    "replaced": "Rewritten",
    "updated": "Updated",
    "data": "New data",
    "renamed": "Renamed",
    "restored": "Restored an earlier version",
}
PICTURE_COLUMNS = 100
EMPTY = "Pages, documents, code and images your creatures make appear here, with every version."


class Pearls:
    """``KtuiShell.pearls``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def open(self, called: str = "") -> None:
        """The one ``called`` so, else the list of all; the chosen one is shown until it is
        closed."""
        shell = self.shell
        if called:
            rows = await self._called(called)
            if len(rows) == 1:
                await self._look_at(rows[0].action)
                return

        async def listed() -> list[Entry]:
            rows = await read_all(shell)
            return rows or [Entry(name=say("No pearls yet"), about=say(EMPTY))]

        search = _TextSearch(shell, lambda: shell.palette.relist(search.entries))
        hint = say("Pearls · a name, words in it, a creature")
        try:
            picked = await shell.palette.pick(hint, say("reading…"), listed, search)
        except RemoteError as exc:
            shell.kt.refused(exc)
            return
        if picked:
            await self._look_at(picked)

    async def _called(self, words: str) -> list[Entry]:
        try:
            rows = await read_all(self.shell, words)
        except RemoteError as exc:
            self.shell.kt.refused(exc)
            return []
        return [row for row in rows if row.name.casefold() == words.casefold()]

    async def _look_at(self, at: str) -> None:
        try:
            await self._show(at)
        except RemoteError as exc:
            self.shell.kt.refused(exc)

    async def _show(self, at: str) -> None:
        """One pearl, by its address: its newest version, and what can be done with it."""
        shell, kt = self.shell, self.shell.kt
        whole, chosen = await kt.get(f"{PEARLS}/{at}"), ""
        while True:
            pearl = whole["pearl"]
            versions = pearl["versions"]
            version = next(
                (one for one in versions if one["version_id"] == chosen), versions[-1]
            )
            older = version is not versions[-1]
            keys = {"b": "open in the browser"}
            if len(versions) > 1:
                keys["v"] = "versions"
            if older:
                keys["r"] = "restore this one"
            if pearl["kind"] in ("doc", "code", "page"):
                keys["y"] = "copy"
            keys |= {"s": "its session", "d": "delete"}
            parts = [_title(pearl, whole["creature"]), _version_text(version)]
            here = f"{PEARLS}/{at}/versions/{named(version['version_id'])}"
            text, body = await self._body(pearl, version, here)
            match await read(shell, " · ".join(parts), body, keys):
                case "b":
                    await kt.open_page(f"pearl/{at}")
                    return
                case "v":
                    chosen = await self._version(versions, version) or chosen
                case "r":
                    await self._restore(at, version["version_id"])
                    whole, chosen = await kt.get(f"{PEARLS}/{at}"), ""
                    shell.app.notify(say("Restored"), "success")
                case "y":
                    shell.app.copy(text)
                case "s":
                    await kt.open_saved(unquote(at.split("/")[0]))
                    return
                case "d":
                    if await self._delete(pearl, at):
                        return
                case _:
                    return

    async def _body(
        self, pearl: dict[str, Any], version: dict[str, Any], at: str
    ) -> tuple[str, str | list[Component]]:
        """The text of a version, and what is shown of it."""
        kind, kt = pearl["kind"], self.shell.kt
        if kind == "image" and version["media_type"] != "image/svg+xml":
            content = await kt.content(f"{at}/content")
            columns = min(PICTURE_COLUMNS, self.shell.size[0] - 6)
            return "", [Image.from_file(content, width=columns, alt=pearl["title"])]
        if kind in ("image", "video"):
            return "", say("A terminal cannot show this: b opens it in the browser.")
        detail = await kt.get(at)
        text = str(detail.get("text") or detail.get("html") or "")
        if kind == "doc":
            return text, text
        if kind == "code":
            return text, [Code(value=text, lang=detail.get("language"))]
        note = say("A page is used in the browser: b opens it. This is its source.")
        return text, [Markdown(source=note), Code(value=text, lang="html")]

    async def _version(
        self, versions: list[dict[str, Any]], shown: dict[str, Any]
    ) -> str:
        rows = [
            {
                "label": _version_text(one),
                "detail": _by(one),
                "value": one["version_id"],
                "current": one is shown,
            }
            for one in reversed(versions)
        ]
        picked = await self.shell.panel(Picker(items=rows, title=say("Versions")))
        return str(picked or "")

    async def _delete(self, pearl: dict[str, Any], at: str) -> bool:
        name = pearl["title"] or say("Untitled")
        question = say("Delete {name} with every version?", name=name)
        if not await self.shell.panel(Confirm(question=question)):
            return False
        session, creature, pearl_id = map(unquote, at.split("/"))
        if (path := self.shell.kt.held(session)) is not None:
            args = self.shell.kt.engine(), path, path.parent, creature, pearl_id
            await _done(delete_pearl_of(*args))
        else:
            await self.shell.kt.delete(f"{PEARLS}/{at}")
        self.shell.app.notify(say("Deleted {name}", name=name), "success")
        return True

    async def _restore(self, at: str, version_id: str) -> None:
        session, creature, pearl_id = map(unquote, at.split("/"))
        if (path := self.shell.kt.held(session)) is None:
            version = f"{PEARLS}/{at}/versions/{named(version_id)}"
            await self.shell.kt.post(f"{version}/restore")
            return
        args = self.shell.kt.engine(), path, path.parent, creature, pearl_id, "restore"
        await _done(change_pearl_of(*args, version_id=version_id))


async def _done(change: Awaitable[Any]) -> None:
    """Awaits a change in the session ktui runs, refused as the server refuses one."""
    try:
        await change
    except (KTError, OSError, ValueError, LookupError) as exc:
        raise RemoteError(str(exc)) from exc


async def read_all(shell: "KtuiShell", search: str = "") -> list[Entry]:
    """The pearls that hold ``search``, those changed last first."""
    asked = {"limit": LISTED, "refresh": "true"}
    if search:
        asked["search"] = search
    answer = await shell.kt.get(PEARLS, **asked)
    return [_entry(row, answer["sessions"]) for row in answer["pearls"]]


class _TextSearch:
    """Adds the pearls in whose text the words typed are."""

    def __init__(self, shell: "KtuiShell", changed: Callable[[], None]):
        self.rows: list[Entry] = []
        self._shell = shell
        self._changed = changed
        self._more: list[Entry] = []
        self._task: asyncio.Task | None = None

    @property
    def entries(self) -> list[Entry]:
        known = {row.action for row in self.rows}
        return [*self.rows, *(row for row in self._more if row.action not in known)]

    def typed(self, query: str) -> None:
        self.close()
        self._more = []
        if query.strip():
            self._task = asyncio.create_task(self._look(query))

    async def _look(self, query: str) -> None:
        await asyncio.sleep(PAUSE_SECONDS)
        try:
            rows = await read_all(self._shell, query)
        except RemoteError as exc:
            logger.debug("pearls not searched", error=str(exc))
            return
        plain = {row.action for row in found(self.rows, query)}
        self._more = [
            replace(row, words=f"{row.words} {query}")
            for row in rows
            if row.action not in plain
        ]
        named_here = {row.action for row in self._more}
        self.rows = [row for row in self.rows if row.action not in named_here]
        self._changed()

    def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None


def _entry(row: dict[str, Any], sessions: dict[str, Any]) -> Entry:
    session = sessions.get(row["session"]) or {}
    kind, mark = KINDS.get(row["kind"], (row["kind"], "·"))
    where = shown_name(session) or session.get("kt_name") or row["session"]
    versions = say("{n} versions", n=row["latest"]) if row["latest"] > 1 else ""
    about = (say("made by {name}", name=row["creature"]), versions, one_line(where, 60))
    at = (row["session"], row["creature"], row["pearl_id"])
    return Entry(
        name=row["title"] or say("Untitled"),
        about=" · ".join(filter(None, about)),
        kind=f"{say(kind)} · {_day(row.get('made_at'))}",
        action="/".join(map(named, at)),
        icon=mark,
        words=row.get("excerpt") or "",
    )


def _day(at: float | None) -> str:
    return when(at) if at else ""


def _title(pearl: dict[str, Any], creature: str) -> str:
    return (
        f"{pearl['title'] or say('Untitled')} · {say('made by {name}', name=creature)}"
    )


def _version_text(version: dict[str, Any]) -> str:
    said = [say("Version {n}", n=version["number"]), _day(version.get("made_at"))]
    if size := version.get("size"):
        said.append(size_text(size))
    return " · ".join(filter(None, said))


def _by(version: dict[str, Any]) -> str:
    change = CHANGES.get((version.get("change") or {}).get("kind"), "")
    who = say("you") if version.get("made_by") == "user" else version.get("by") or ""
    return " · ".join(filter(None, (say(change) if change else "", who)))


__all__ = ["Pearls", "read_all"]
