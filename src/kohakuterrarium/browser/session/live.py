"""The session as a screen the user sees live and shares with the creature."""

import asyncio
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.browser.dialogs import DialogManager
from kohakuterrarium.browser.downloads import Downloads
from kohakuterrarium.browser.driver.protocol import ChooserDriver
from kohakuterrarium.browser.errors import (
    BrowserError,
    BrowserTimeoutError,
    DialogOpenedError,
    DialogPendingError,
    DriverError,
    PageClosedError,
)
from kohakuterrarium.browser.live.files import HandedFiles
from kohakuterrarium.browser.live.focus import (
    FOCUS_JS,
    choose_js,
    focused,
    private_js,
)
from kohakuterrarium.browser.live.inputs import checked
from kohakuterrarium.browser.live.logins import FIELDS_JS, LoginSigns, signs_of
from kohakuterrarium.browser.live.view import LiveView
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.secrets import SecretStore
from kohakuterrarium.browser.session.types import (
    CLOSED,
    PROBE_TIMEOUT_S,
    READY,
)
from kohakuterrarium.browser.tabs import Tab, TabRegistry
from kohakuterrarium.screen.control import USER, Control
from kohakuterrarium.screen.errors import InputLeftOutError
from kohakuterrarium.screen.source import Glance
from kohakuterrarium.screen.steps import Steps
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

USED = (
    "The user has worked in this browser since your last call; pages and the active "
    "tab may be others now."
)
TAKEN_OVER = "the user took over the browser; go on, your next call waits until they give it back"
OVERTAKEN = (
    "the user worked in the browser since your last call; nothing was done, go on from "
    "the page as it is now"
)
WHERE = "browser"
# After these the field with the keyboard may be another one.
MOVES_FOCUS = frozenset({"up", "click", "key"})
KEEPS_FOCUS = frozenset({"move", "down", "scroll", "type"})
# A page behind an open dialog takes nothing else.
BESIDE_DIALOG = frozenset({"answer", "tab", "new_tab", "close_tab"})


class SessionLiveMixin:
    """Who has the browser, what goes on in it, and what the user does there."""

    where = WHERE
    options: BrowserOptions
    # owned by SessionLifecycleMixin
    _state: str
    _tabs: TabRegistry
    _dialogs: DialogManager
    _downloads: Downloads
    _secrets: SecretStore
    _nav_counts: dict[str, int]
    _spawn: Callable[..., Any]

    def _init_live(self) -> None:
        self.control = Control()
        self.steps = Steps()
        self.doing = False
        # counts the model's answers; 0 where nobody does
        self.round = 0
        # up to this answer the model does not know what the user did
        self._told_round = 0
        self._title_of: dict[str, str] = {}
        self._reading_titles = False
        self._focus: dict[str, Any] | None = None
        self._handed = HandedFiles()
        self._wants_files: tuple[Tab, int, ChooserDriver] | None = None

    @property
    def running(self) -> bool:
        return self._state == READY

    @property
    def over(self) -> bool:
        return self._state == CLOSED

    @property
    def size(self) -> tuple[int, int]:
        return self.options.viewport

    @property
    def tab_in_front(self) -> Tab | None:
        return self._tabs.active

    def live_in_use(self) -> bool:
        """Whether somebody watches the browser or works in it."""
        return self.control.watched or self.control.holder == USER

    def about(self) -> dict[str, Any]:
        """The tabs, and what the page asks of the user that no picture shows."""
        front, dialog = self._tabs.active, self._dialogs.pending
        chooser = self._chooser()
        return {
            "tabs": [
                {
                    "id": tab.id,
                    "title": self._redact(self._title_of.get(tab.id, "")),
                    "url": self._redact(tab.page.url),
                }
                for tab in self._tabs
            ],
            "tab": front.id if front else None,
            "dialog": dialog
            and {
                "kind": dialog.kind,
                "message": self._redact(dialog.message),
                "default": self._redact(dialog.default_value),
            },
            "field": self._focus,
            "files": chooser and {"multiple": chooser.multiple},
            "saved": self._saved(),
        }

    def _saved(self) -> dict[str, Any] | None:
        """The download that ended last; without a ``path`` it was not kept, for ``reason``."""
        last = self._downloads.last
        if last is None:
            return None
        number, *told = last
        name, path, reason = map(self._redact, told)
        return {"id": number, "name": name, "path": path, "reason": reason}

    def asked_for_files(self, tab: Tab, chooser: ChooserDriver) -> None:
        """The page in ``tab`` wants files; one that the creature clicked asks nobody."""
        if self.control.holder == USER or not self.doing:
            self._wants_files = tab, self._nav_counts.get(tab.id, 0), chooser

    def _chooser(self) -> ChooserDriver | None:
        """What the page in front waits for, unless another page was loaded there since."""
        if self._wants_files is None:
            return None
        tab, loaded, chooser = self._wants_files
        here = tab is self._tabs.active and loaded == self._nav_counts.get(tab.id, 0)
        return chooser if here else None

    def _forget_files(self) -> None:
        self._wants_files = None
        self._handed.forget()

    async def glance(self) -> Glance:
        """The tab in front, and whether a password or a secret can be read there."""
        tab = self._tabs.active
        if tab is None:
            return Glance()
        if self._dialogs.pending is not None:
            raise DialogPendingError("the page waits for the answer to its dialog")
        script = private_js(with_text=bool(self._secrets.names))
        found = await self._call(
            tab, lambda: tab.page.probe(script, PROBE_TIMEOUT_S), PROBE_TIMEOUT_S, "it"
        )
        if found.failed:
            raise DriverError("a part of the page did not answer")
        asks = any(one["asks"] for one in found.results)
        text = "\n".join(one["text"] for one in found.results)
        title = (await self._titles([tab]))[0]
        parts = urlsplit(tab.page.url)
        host = parts.netloc.rpartition("@")[2]
        address = parts._replace(netloc=host, query="", fragment="")
        return Glance(
            title=self._redact(title),
            url=self._redact(address.geturl()),
            private=asks or self._secrets.redact(text) != text,
        )

    async def login_signs(self) -> LoginSigns | None:
        """What the page in front shows of a login; ``None`` while it does not answer."""
        tab = self._tabs.active
        if tab is None or self._dialogs.pending is not None:
            return None

        async def cookies() -> list[dict]:
            return (await tab.page.devtools("Network.getCookies"))["cookies"]

        try:
            found = await self._call(
                tab,
                lambda: tab.page.probe(FIELDS_JS, PROBE_TIMEOUT_S),
                PROBE_TIMEOUT_S,
                "it",
            )
            named = await self._call(tab, cookies, PROBE_TIMEOUT_S, "it")
        except BrowserError:
            return None
        if found.failed:
            return None
        return signs_of(tab.page.url, found.results, named)

    def checked(self, step: Any, size: tuple[int, int]) -> list[dict[str, Any]]:
        """An input of the user as steps of a browser."""
        return [checked(step, size)]

    async def viewer(self) -> LiveView:
        """A connection for the user's panel; starts the browser if needed."""
        if not self.running:
            async with self._operation(quiet=True):
                pass
        return LiveView(self)

    def read_titles_soon(self) -> None:
        # a page behind its dialog does not answer
        if not self._reading_titles and self._dialogs.pending is None:
            self._reading_titles = True
            self._spawn(self._read_titles())

    async def _read_titles(self) -> None:
        try:
            tabs = list(self._tabs)
            titles = await self._titles(tabs)
            self._title_of = {tab.id: title for tab, title in zip(tabs, titles)}
        finally:
            self._reading_titles = False

    async def by_hand(self, step: dict[str, Any]) -> None:
        """Do one input of the user in the tab in front."""
        kind = step["do"]
        if self._dialogs.pending is not None and kind not in BESIDE_DIALOG:
            raise InputLeftOutError("the page waits for the answer to its dialog")
        match kind:
            case "answer":
                await self._answer(step["accept"], step["text"])
            case "tab":
                await self._to_front(self._tabs.select(step["id"]))
            case "new_tab":
                await self._open_tab()
            case "close_tab":
                await self._close_by_hand(self._tabs.get(step["id"]))
            case "go":
                url = self._check_url(step["url"])
                tab = self._tabs.active or await self._open_tab()
                self._spawn(self._load_by_hand(tab, url, None))
            case "history":
                tab = self._tabs.get()
                self._spawn(self._load_by_hand(tab, None, step["step"]))
            case "choose":
                await self._choose(self._tabs.get(), step["index"])
            case "file":
                piece = step["file"], step["at"], step["name"], step["data"]
                await asyncio.to_thread(self._handed.take, *piece)
            case "files":
                await self._hand_over(step["sizes"])
            case _:
                tab = self._tabs.get()
                await self._on_page(tab, lambda: tab.page.by_hand(step))
        if kind in MOVES_FOCUS and self._dialogs.pending is None:
            await self._look_at_focus(clicked=kind != "key")
        elif kind not in KEEPS_FOCUS:
            self._focus = None

    async def _on_page(self, tab: Tab, work: Callable[[], Any]) -> Any:
        """Run ``work``; a dialog it opens stands beside the picture, which is no fault."""
        try:
            return await self._call(tab, work, self.options.action_timeout_s, "it")
        except DialogOpenedError:
            return None

    async def _load_by_hand(self, tab: Tab, url: str | None, step: str | None) -> None:
        """Open a page for the user, who sees what came of it and may go elsewhere meanwhile."""
        timeout = self.options.nav_timeout_s
        try:
            if url is not None:
                await self._on_page(tab, lambda: tab.page.goto(url, timeout))
            else:
                await self._on_page(tab, lambda: tab.page.history(step, timeout))
        except BrowserError as exc:
            logger.debug("A page was not opened", error=str(exc))

    async def _to_front(self, tab: Tab) -> None:
        timeout = self.options.action_timeout_s
        await self._on_page(tab, lambda: tab.page.bring_to_front(timeout))

    async def _close_by_hand(self, tab: Tab) -> None:
        try:
            await self._on_page(
                tab, lambda: tab.page.close(self.options.action_timeout_s)
            )
        except PageClosedError:
            pass
        if self._tabs.remove(tab.page) is not None:
            self._forget_tab(tab)

    async def _answer(self, accept: bool, text: str | None) -> None:
        record = await self._dialogs.answer(accept, text)
        await self._dialogs.collect(record.tab_id, self.options.action_timeout_s)

    async def _choose(self, tab: Tab, index: int) -> None:
        # its own list is still open, unseen
        await self._on_page(
            tab, lambda: tab.page.by_hand({"do": "key", "keys": "Escape"})
        )
        await self._on_page(
            tab, lambda: tab.page.probe(choose_js(index), PROBE_TIMEOUT_S)
        )

    async def _hand_over(self, sizes: list[int]) -> None:
        """Give the page the files the user chose; with none it waits no longer."""
        chooser, tab = self._chooser(), self._tabs.active
        if not sizes:
            self._wants_files = None
            return
        if chooser is None:
            raise BrowserError("the page does not ask for a file any more")
        files, timeout = self._handed.chosen(sizes), self.options.action_timeout_s
        self._wants_files = None
        await self._on_page(tab, lambda: chooser.give(files, timeout))

    async def _look_at_focus(self, clicked: bool) -> None:
        """Note a password field, and the choices of a list that was ``clicked``."""
        tab, self._focus = self._tabs.active, None
        if tab is None:
            return
        try:
            found = await self._on_page(
                tab, lambda: tab.page.probe(FOCUS_JS, PROBE_TIMEOUT_S)
            )
        except (DriverError, BrowserTimeoutError):
            return
        field = focused(found.results) if found is not None else None
        if field and (clicked or field["kind"] == "password"):
            self._focus = field


__all__ = ["OVERTAKEN", "SessionLiveMixin", "TAKEN_OVER", "USED"]
