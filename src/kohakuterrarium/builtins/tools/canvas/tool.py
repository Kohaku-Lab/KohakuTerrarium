"""Make, change and read pearls: pages, documents, code and images on the canvas.

A page is HTML that runs in a sandboxed frame and may exchange messages with the
creature. Every change of a pearl is a version kept in the session.
"""

import asyncio
import json
from collections.abc import Awaitable
from dataclasses import replace
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import unquote

from kohakuterrarium.builtins.tools.canvas.call import (
    SURFACES,
    CanvasCall,
    current_arguments,
    parse_call,
    shortened_arguments,
)
from kohakuterrarium.builtins.tools.canvas.desk import Desk, desk_of
from kohakuterrarium.builtins.tools.canvas.hosts import parse_allowed_hosts
from kohakuterrarium.builtins.tools.canvas.page import (
    NO_PICTURE,
    RENDERER,
    page_answer,
    page_fallback,
    page_faults,
    page_spec,
)
from kohakuterrarium.builtins.tools.canvas.picture import (
    Picture,
    drawing,
    keep_picture,
    load_picture,
)
from kohakuterrarium.builtins.tools.media.canvas_preview import (
    build_image_canvas_preview,
)
from kohakuterrarium.builtins.tools.media.image_inputs import file_data_url, png_url
from kohakuterrarium.builtins.tools.media.svg import (
    draw_svg,
    with_pictures,
    without_pictures,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.tools.gate import router_renderers
from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolContext,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.session.pearls.book import KeptVersion, PearlBook, pearl_book
from kohakuterrarium.session.pearls.record import (
    PICTURES,
    image_pearl_id,
    new_pearl_id,
    new_version,
)
from kohakuterrarium.session.pearls.texts import (
    TEXT_TYPES,
    apply_edits,
    carry_edits,
    changes_between,
    keep_text,
)
from kohakuterrarium.utils.file.text.form import read_form

MAX_DATA_BYTES = 64 * 1024
# A longer list of what somebody else changed is left for the creature to read.
MAX_SHOWN_CHANGES = 2000
OPTIONS = {
    "allowed_hosts": None,
    "default_surface": "canvas",
    "max_document_kb": 256,
}
# Files that a page shows in ``<img>``.
PICTURE_FILES = frozenset(
    (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".bmp")
)
NOBODY = "nobody is looking at the canvas right now"
UNSEEN = f"kept in the session; {NOBODY}"
NO_PLACE = "there is no session to keep it in; answer in text instead"


@register_builtin("canvas")
class CanvasTool(BaseTool):
    """Put pages, documents, code and images beside the chat, with versions.

    A pearl made while nobody looks waits in the session. With
    ``always_offered`` the model sees the tool in any client; otherwise only while
    one that draws pages is attached.
    """

    works = "here_with_files"
    changes_nothing = True
    shows_draft: ClassVar[bool] = True
    needs_context: bool = True
    guidance_renderers: ClassVar[frozenset[str]] = frozenset({RENDERER})
    path_arguments: ClassVar[dict[str, str]] = {"path": "read"}

    def __init__(
        self, config: ToolConfig | None = None, *, always_offered: bool = True, **given
    ):
        super().__init__(config)
        extra = self.config.extra
        self._given = {
            name: value
            for name in OPTIONS
            if (value := given.get(name, extra.get(name))) is not None
        }
        self.always_offered = always_offered
        # The version of each pearl that this creature has last seen.
        self._seen: dict[str, KeptVersion] = {}
        # Pearls with somebody else's changes that the creature has not read.
        self._unread: set[str] = set()
        self._apply()

    def _apply(self, others: dict[str, Any] | None = None) -> None:
        options = {**OPTIONS, **(others or {}), **self._given}
        self.allowed_hosts = parse_allowed_hosts(options["allowed_hosts"])
        self.default_surface = options["default_surface"]
        if self.default_surface not in SURFACES:
            raise ValueError(f"default_surface must be one of {SURFACES}")
        self.max_document_bytes = int(options["max_document_kb"]) * 1024
        self.requires_renderers = (
            frozenset() if self.always_offered else frozenset({RENDERER})
        )

    def configure(self, given: dict[str, Any]) -> None:
        """Work with the options in ``given`` instead of those of before."""
        before, self._given = self._given, dict(given)
        try:
            self._apply()
        except ValueError:
            self._given = before
            raise

    def join(self, other: "CanvasTool") -> None:
        """Also stand for ``other``: its options where this tool has none of its own."""
        self.always_offered = self.always_offered or other.always_offered
        self._apply(other._given)

    @property
    def tool_name(self) -> str:
        return "canvas"

    @property
    def description(self) -> str:
        return (
            "Put a page (HTML app), document, code, image or SVG logo on the canvas. Use it for "
            "what the user will keep, use or change. Not for project files - use write."
        )

    def draft(self, arguments: dict[str, Any]) -> dict[str, Any] | None:
        """The text of a new pearl or version, with what it is as far as known."""
        try:
            args = current_arguments(arguments)
        except ValueError:
            return None
        if not args.get("content"):
            return None
        said = {key: args.get(key) or "" for key in ("pearl", "kind", "title")}
        return {**said, "text": args["content"]}

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str:
        """How to write a page for the frame it runs in."""
        if self.allowed_hosts:
            network = (
                "Scripts, styles and fonts load only from "
                + ", ".join(self.allowed_hosts)
                + " (pin versions)."
            )
        else:
            network = "There is no network: inline every script and style."
        return (
            "A page is a self-contained HTML document, seen in a pane of about "
            "400px, in the chat or full screen (`kt.viewport`): build it responsive. "
            + network
            + " `<img src>` also takes a path in the working folder. Pass "
            "large data as `data` (`kt.data`); `kt.send(name, data)` brings you "
            "results to act on. When the user named no look, take KT's: "
            '`<link rel="stylesheet" href="kohaku-gems">`, light and dark itself; '
            "in your own look set each ground with its words. Before your first "
            "page read `info` on `canvas` (how much is enough) and `canvas:gems`. "
            "Begin with the work, no slogan or banner; say each thing once. "
            "A `doc` is Markdown with Mermaid and formulas; a logo or icon is an "
            "`image` with SVG as `content`. Change a pearl with `edits`."
        )

    def compact_arguments(self, args: dict[str, Any]) -> dict[str, Any] | None:
        return shortened_arguments(args)

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        try:
            call = parse_call(args)
            if call.action == "make" and call.kind == "image":
                return await self._show_image(call, context)
            agent = getattr(context, "agent", None)
            if agent is None:
                return ToolResult(error="canvas needs a running creature")
            book = pearl_book(agent)
            match call.action:
                case "read":
                    return await self._read(call, book)
                case "edit":
                    return await self._edit(
                        call, await desk_of(call.pearl, context), book
                    )
                case _ if call.kind == "page":
                    return await self._make_page(call, book, context)
                case _:
                    return await self._make_text(call, book, context)
        except (OSError, ValueError, NotFoundError) as e:
            return ToolResult(error=str(e))

    # -- what a call brings ---------------------------------------------

    def _file(self, path: str, context: ToolContext | None) -> Path:
        """The local file ``path`` names, when this creature may read it.

        Of a creature that works on another computer it is a copy; blocks until it is
        here.
        """
        if (hands := hands_of(context)) is not None:
            return hands.brought_now(path, context)
        found = resolve_tool_path(path, context)
        if context and context.path_guard:
            refused = context.path_guard.check(str(found))
            if refused:
                raise ValueError(refused)
        if not found.exists():
            raise ValueError(f"File not found: {path}")
        if not found.is_file():
            raise ValueError(f"Not a file: {path}")
        return found

    async def _text(self, call: CanvasCall, context: ToolContext | None) -> str:
        """The whole text a call gives, inline or from a file."""
        text = call.content
        if call.path:
            file = self._file(call.path, context)
            if file.stat().st_size > self.max_document_bytes:
                raise ValueError(self._too_large())
            text, _ = await asyncio.to_thread(read_form, file)
        return self._checked(text)

    def _checked(self, text: str | None) -> str:
        if text is None or not text.strip():
            raise ValueError("a pearl needs non-empty content")
        if len(text.encode("utf-8")) > self.max_document_bytes:
            raise ValueError(self._too_large())
        return text

    def _too_large(self) -> str:
        return f"the content exceeds {self.max_document_bytes // 1024} KB"

    @staticmethod
    def _checked_data(data: Any) -> Any:
        if data is not None:
            size = len(json.dumps(data, ensure_ascii=False, default=str))
            if size > MAX_DATA_BYTES:
                raise ValueError(f"data exceeds {MAX_DATA_BYTES // 1024} KB")
        return data

    def _faults(
        self, html: str, context: ToolContext | None, no_picture: str = NO_PICTURE
    ) -> str:
        """What in a page will not work, to say in the result."""

        def is_picture(name: str) -> bool:
            if context is None:
                return False
            try:
                return (
                    self._file(unquote(name), context).suffix.lower() in PICTURE_FILES
                )
            except (OSError, ValueError):
                return False

        return page_faults(html, self.allowed_hosts, is_picture, no_picture)

    # -- make -----------------------------------------------------------

    async def _make_page(
        self, call: CanvasCall, book: PearlBook, context: ToolContext
    ) -> ToolResult:
        widgets = getattr(context, "widgets", None)
        if widgets is None:
            return ToolResult(error="a page needs an output router")
        if not call.title:
            raise ValueError("make needs a title")
        html = await self._text(call, context)
        data = self._checked_data(call.data)
        surface = call.surface or self.default_surface
        artifact = keep_text(book.store, "page", html)
        looking = _anybody_looks(context)
        if not looking and not artifact:
            return ToolResult(output=f"{NOBODY}, {NO_PLACE}", exit_code=0)
        handle = await widgets.open(
            RENDERER,
            page_spec(html, book.store, artifact, data, self.allowed_hosts),
            title=call.title,
            surface=surface,
            fallback=page_fallback(call.title),
            unseen=True,
        )
        kept = await self._add(
            book,
            handle.id,
            "page",
            call.title,
            html,
            artifact,
            data,
            surface,
            job_id=context.job_id,
        )
        shown = f"page {kept.pearl_id} version {kept.number} "
        shown += f"shown in {surface}" if looking else UNSEEN
        faults = asyncio.to_thread(self._faults, html, context)
        return await self._shown(handle, call, shown, context, faults)

    async def _make_text(
        self, call: CanvasCall, book: PearlBook, context: ToolContext
    ) -> ToolResult:
        if not call.title:
            raise ValueError("make needs a title")
        text = await self._text(call, context)
        artifact = keep_text(book.store, call.kind, text)
        if not artifact:
            return ToolResult(
                output=f"the {call.kind} is not kept: {NO_PLACE}", exit_code=0
            )
        kept = await self._add(
            book,
            new_pearl_id(),
            call.kind,
            call.title,
            text,
            artifact,
            job_id=context.job_id,
        )
        return ToolResult(output=_made(kept, context), exit_code=0)

    async def _show_image(
        self, call: CanvasCall, context: ToolContext | None
    ) -> ToolResult:
        """Make an image, while nobody else changes the pearl it may already have."""
        agent = getattr(context, "agent", None)
        if agent is None:
            return await self._make_image(call, context)
        async with pearl_book(agent).lock:
            return await self._make_image(call, context)

    async def _make_image(
        self,
        call: CanvasCall,
        context: ToolContext | None,
        pearl_id: str = "",
        desk: Desk | None = None,
    ) -> ToolResult:
        """Show an image file; the same file again is the next version of its pearl.

        Whoever calls it for a running creature holds the lock of its pearls.
        """
        picture, missing = await self._picture(call, context)
        file = picture.path
        agent = getattr(context, "agent", None)
        book = pearl_book(agent) if agent is not None else None
        store = getattr(agent, "session_store", None)
        by = desk.by if desk is not None else ""
        if by:
            book, store = desk.book, desk.book.store
        url, artifact = keep_picture(store, picture)
        shown = str(file.resolve()) if call.path else file.name
        size = f"{len(picture.data) // 1024}KB, {picture.suffix}"
        what = f"{call.path or file.name} ({size})"
        said = f"Canvas: {what}"
        if not pearl_id:
            pearl_id = image_pearl_id(shown) if call.path else new_pearl_id()
        preview = build_image_canvas_preview(
            shown, url, lang=picture.suffix, nbytes=len(picture.data)
        )
        preview["pearl_id"] = pearl_id
        if artifact:
            earlier = None if call.title else await book.version(pearl_id)
            version = new_version(
                pearl_id,
                "image",
                call.title or (earlier.title if earlier else file.name),
                artifact,
                media_type=picture.media_type,
                size=len(picture.data),
                change=_change_of(call, True, False) if call.edits else None,
                by=by,
                job_id=context.job_id,
            )
            kept = await book.add(version, picture.data)
            self._saw(kept)
            said = f"{_made(kept, context)}: {what}"
            # A layout with cards shows the picture there and not with the call.
            preview["version_id"] = version["version_id"]
            if not call.path:
                said += f"\nFile, for other tools: {(store.artifacts_dir / artifact).as_posix()}"
        if missing:
            said += f"; not found and so not shown in it: {', '.join(missing)}"
        return ToolResult(
            output=[TextPart(text=said), *await _look(picture, url)],
            exit_code=0,
            # The picture of another creature's pearl shows with that creature.
            metadata={} if by else {"canvas_preview": preview},
        )

    async def _picture(
        self, call: CanvasCall, context: ToolContext | None
    ) -> tuple[Picture, list[str]]:
        """The picture a call gives, and the files an SVG names that are not there."""
        if call.path:
            file = self._file(call.path, context)
            picture = await asyncio.to_thread(load_picture, file)
            if picture.suffix != "svg":
                return picture, []
            text = picture.data.decode("utf-8", errors="replace")
        elif call.content is not None:
            if not call.title:
                raise ValueError("make needs a title")
            file, text = None, call.content
        else:
            raise ValueError("an image needs the path of a file, or an SVG as content")

        def read(name: str) -> str:
            beside = file.parent / name if file is not None else None
            hands = hands_of(context)
            if hands is not None and beside is not None:
                return file_data_url(hands.beside_now(file, name, context))
            there = beside is not None and beside.is_file()
            return file_data_url(self._file(str(beside) if there else name, context))

        whole, missing = await asyncio.to_thread(with_pictures, text, read)
        if file is not None:
            return replace(picture, data=whole.encode("utf-8")), missing
        return drawing(call.title, whole), missing

    # -- edit -----------------------------------------------------------

    async def _edit(
        self, call: CanvasCall, desk: Desk, caller: PearlBook
    ) -> ToolResult:
        book, context = desk.book, desk.context
        async with book.lock:
            newest = await book.version(call.pearl)
            if newest is None:
                return ToolResult(error=await caller.missing(call.pearl))
            meanwhile = ""
            if call.changes and not self._is_based_on(call, newest, caller.creature):
                carried = await self._carried(call, book, newest)
                if carried is None:
                    self._saw(newest)
                    self._unread.discard(newest.pearl_id)
                    return await _behind(newest, call.version, book.store)
                call = replace(call, content=carried[0])
                meanwhile = self._meanwhile(newest, carried[1])
            if newest.kind == "image" and call.new_text:
                if call.edits is not None and not newest.has_text:
                    raise ValueError("only an SVG takes edits; give the path of a file")
                if call.edits is not None and call.content is None:
                    text = apply_edits(newest.text, call.edits)
                    call = replace(call, content=text)
                call = replace(call, title=call.title or newest.title)
                shown = await self._make_image(call, context, newest.pearl_id, desk)
                await desk.tell(newest)
                return shown
            if newest.kind == "video" and call.new_text:
                raise ValueError("a video does not change; make a new one")
            if call.wait_for and newest.kind != "page":
                raise ValueError("wait_for works with a page")
            if call.wait_for and not desk.is_there:
                raise ValueError(f"{newest.creature} has left, so its page is not open")
            handle = self._page_handle(newest, context) if desk.is_there else None
            kept = await self._change(call, desk, newest, handle)
            await desk.tell(newest)
        if kept is newest:
            said = f"{newest.kind} {newest.pearl_id} stays at version {newest.number}"
            if call.title:
                said += f', now called "{call.title}"'
        else:
            said = f"{kept.kind} {kept.pearl_id} is now version {kept.number}"
        faults = None
        if kept is not newest and kept.kind == "page" and kept.text != newest.text:
            no_picture, there = desk.pictures()
            faults = asyncio.to_thread(self._faults, kept.text, there, no_picture)
        return await self._shown(handle, call, said + meanwhile, context, faults)

    def _is_based_on(self, call: CanvasCall, newest: KeptVersion, caller: str) -> bool:
        """Whether the creature knows the newest version it is about to change."""
        whole = call.edits is None and (call.content is not None or bool(call.path))
        if whole and newest.pearl_id in self._unread:
            return False
        if call.version is not None:
            return call.version == newest.number
        seen = self._seen.get(newest.pearl_id)
        if seen is None:
            # Since a restart: its own version takes edits, whose texts must match.
            only_edits = call.edits is not None and not whole and call.data is None
            made_it = (newest.by or newest.creature) == caller
            return only_edits and newest.made_by == "creature" and made_it
        return not set(seen.ids).isdisjoint(newest.ids)

    async def _carried(
        self, call: CanvasCall, book: PearlBook, newest: KeptVersion
    ) -> tuple[str, str] | None:
        """The newest text with the edits of an older version, and what it had changed.

        ``None`` when the two are in conflict.
        """
        base = self._seen.get(newest.pearl_id)
        if call.version is not None and (base is None or base.number != call.version):
            base = await book.version(newest.pearl_id, call.version)
        if base is None or call.edits is None or not newest.has_text:
            return None
        if call.title and base.title != newest.title:
            return None
        if call.data is not None and base.data != newest.data:
            return None
        text = await asyncio.to_thread(carry_edits, base.text, newest.text, call.edits)
        if text is None:
            return None
        changes = await asyncio.to_thread(changes_between, base.text, newest.text)
        return text, changes

    def _meanwhile(self, newest: KeptVersion, changes: str) -> str:
        """What to tell about the version that edits of an older one were applied to."""
        said = (
            f"; {newest.who} had made version {newest.number} meanwhile and "
            "your edits are applied to that one"
        )
        if len(changes) <= MAX_SHOWN_CHANGES:
            return f"{said}. It had changed:\n{changes}"
        self._unread.add(newest.pearl_id)
        return f"{said}; read it before you replace the whole"

    @staticmethod
    def _page_handle(newest: KeptVersion, context: ToolContext) -> Any:
        """The running page of a pearl; ``None`` for a document or code."""
        if newest.kind != "page":
            return None
        widgets = context.widgets
        record = widgets.find(newest.pearl_id) if widgets is not None else None
        if record is None or record.renderer != RENDERER:
            raise ValueError(f"no page with id {newest.pearl_id!r}")
        if record.closed:
            raise ValueError(f"page {newest.pearl_id} is closed; make a new one")
        return widgets.handle(newest.pearl_id)

    async def _change(
        self,
        call: CanvasCall,
        desk: Desk,
        newest: KeptVersion,
        handle: Any,
    ) -> KeptVersion:
        """Add what ``call`` changes as a version; ``newest`` itself when it is equal."""
        book, context = desk.book, desk.context
        text = newest.text
        if call.edits is not None and call.content is None:
            text = self._checked(apply_edits(text, call.edits))
        elif call.new_text:
            text = await self._text(call, context)
        data = newest.data
        if call.data is not None and newest.kind == "page":
            data = self._checked_data(call.data)
        title = call.title or newest.title
        changed = (text, data) != (newest.text, newest.data)
        if not changed and title == newest.title:
            return newest
        if newest.kind in PICTURES:
            return await self._rename_picture(desk, newest, title)
        artifact = keep_text(book.store, newest.kind, text)
        if handle is not None:
            spec = page_spec(text, book.store, artifact, data, self.allowed_hosts)
            await handle.update(
                spec=spec if changed else None,
                title=call.title or None,
                fallback=page_fallback(title) if call.title else None,
            )
            if not changed:
                book.rename(newest.pearl_id, title)
                return newest
        change = _change_of(call, text != newest.text, data != newest.data)
        kept = await self._add(
            book,
            newest.pearl_id,
            newest.kind,
            title,
            text,
            artifact,
            data,
            newest.surface,
            change,
            desk.by,
            context.job_id,
        )
        return kept if changed else newest

    async def _rename_picture(
        self, desk: Desk, newest: KeptVersion, title: str
    ) -> KeptVersion:
        """Give a picture or video another title; its content and version stay."""
        version = new_version(
            newest.pearl_id,
            newest.kind,
            title,
            newest.artifact,
            media_type=newest.media_type,
            size=len(newest.content),
            change={"kind": "renamed"},
            by=desk.by,
            surface=newest.surface,
            job_id=desk.context.job_id,
        )
        self._saw(await desk.book.add(version, newest.content))
        return newest

    async def _add(
        self,
        book: PearlBook,
        pearl_id: str,
        kind: str,
        title: str,
        text: str,
        artifact: str,
        data: Any = None,
        surface: str = "canvas",
        change: dict[str, Any] | None = None,
        by: str = "",
        job_id: str = "",
    ) -> KeptVersion:
        content = text.encode("utf-8")
        version = new_version(
            pearl_id,
            kind,
            title,
            artifact,
            media_type=TEXT_TYPES[kind],
            size=len(content),
            change=change,
            by=by,
            data=data,
            allowed_hosts=list(self.allowed_hosts),
            surface=surface,
            job_id=job_id,
        )
        kept = await book.add(version, content)
        self._saw(kept)
        return kept

    # -- read and answer ------------------------------------------------

    async def _read(self, call: CanvasCall, book: PearlBook) -> ToolResult:
        if not call.pearl:
            return ToolResult(output=_listed(await book.listing(), book), exit_code=0)
        kept = await book.version(call.pearl, call.version)
        if kept is None:
            return ToolResult(error=await book.missing(call.pearl, call.version))
        if kept.number == kept.latest:
            self._saw(kept)
            self._unread.discard(kept.pearl_id)
        return await _content(kept, book.store)

    def _saw(self, kept: KeptVersion) -> None:
        self._seen[kept.pearl_id] = kept

    async def _shown(
        self,
        handle: Any,
        call: CanvasCall,
        said: str,
        context: ToolContext,
        faults: Awaitable[str] | None = None,
    ) -> ToolResult:
        """What to say of a page that is shown now, with its ``faults``, which may take
        a while to find, and the message it was to wait for."""
        looking = _anybody_looks(context)
        if call.wait_for and looking and handle is not None:
            # The page runs already: its message is listened for first.
            answer = page_answer(handle, call.wait_for, call.timeout_s)
            told, found = await asyncio.gather(answer, faults or _no_faults())
            return ToolResult(output=f"{said}{found}{told}", exit_code=0)
        said += await faults if faults is not None else ""
        if call.wait_for and not looking:
            said = f"{said}; {NOBODY}, so there is no message to wait for"
        return ToolResult(output=said, exit_code=0)


async def _no_faults() -> str:
    return ""


def _anybody_looks(context: ToolContext | None) -> bool:
    """Whether a client that shows the canvas is attached."""
    router = getattr(getattr(context, "agent", None), "output_router", None)
    return RENDERER in router_renderers(router)


def _change_of(call: CanvasCall, new_text: bool, new_data: bool) -> dict[str, Any]:
    if not new_text:
        return {"kind": "data" if new_data else "renamed"}
    if call.edits is not None:
        return {"kind": "edited", "edits": len(call.edits)}
    return {"kind": "replaced"}


def _made(kept: KeptVersion, context: ToolContext | None) -> str:
    """What a new document, code or image version is, and whether anybody sees it."""
    where = "on the canvas" if _anybody_looks(context) else UNSEEN
    return f"{kept.kind} {kept.pearl_id} version {kept.number} {where}"


def _listed(rows: list[dict[str, Any]], book: PearlBook) -> str:
    if not rows:
        return "there are no pearls in this session yet"
    lines = []
    for row in rows:
        line = (
            f'{row["kind"]} {row["pearl_id"]} "{row["title"]}" version {row["latest"]}'
        )
        if row["creature"] != book.creature:
            line += f" (made by {row['creature']})"
        lines.append(line)
    return "\n".join(lines)


async def _look(picture: Picture, url: str) -> list[ImagePart]:
    """What a model sees of a picture; nothing of an SVG that cannot be drawn."""
    if picture.suffix == "svg":
        drawn = await asyncio.to_thread(draw_svg, picture.data)
        if drawn is None:
            return []
        url = png_url(drawn)
    name = picture.path.name
    return [ImagePart(url=url, detail="auto", source_type="file", source_name=name)]


async def _content(kept: KeptVersion, store: Any, note: str = "") -> ToolResult:
    """One version as a result: what it is, then its text or picture."""
    head = f'{note}{kept.kind} {kept.pearl_id} "{kept.title}" version {kept.number}'
    if kept.number != kept.latest:
        head += f" (the newest is {kept.latest})"
    head += f", {len(kept.content)} bytes, last changed by {kept.who}"
    if kept.data is not None:
        head += f"\ndata: {json.dumps(kept.data, ensure_ascii=False)}"
    if kept.kind in PICTURES and kept.has_text:
        head += f"\n\n{without_pictures(kept.text)}"
    elif kept.has_text:
        head += f"\n\n{kept.text}"
    if kept.kind not in PICTURES:
        return ToolResult(output=head, exit_code=0)
    path = store.artifacts_dir / kept.artifact
    if not kept.has_text:
        head += f"\nFile: {path.as_posix()}"
    if kept.kind == "video":
        return ToolResult(output=head, exit_code=0)
    url = artifact_served_url(store, kept.artifact, path)
    picture = Picture(path, kept.content, path.suffix.lstrip(".").lower())
    return ToolResult(
        output=[TextPart(text=head), *await _look(picture, url)], exit_code=0
    )


async def _behind(newest: KeptVersion, based_on: int | None, store: Any) -> ToolResult:
    """The answer to an edit that does not start from the newest version."""
    known = (
        f"not version {based_on}"
        if based_on not in (None, newest.number)
        else "which you have not seen yet"
    )
    note = (
        f"Nothing was changed: the newest is version {newest.number}, made by "
        f"{newest.who}, {known}. It is below; repeat your change on it with "
        f"version={newest.number}.\n\n"
    )
    result = await _content(newest, store, note)
    result.exit_code = 1
    return result


__all__ = ["CanvasTool"]
