"""Navigation and snapshots: ``navigate`` (url / back / forward / reload) and ``snapshot``.

A navigation counts as blocked only when the session's own proxy recorded a
blocked decision during it for a host on its redirect chain; response
headers never decide it.
"""

from urllib.parse import urldefrag

from kohakuterrarium.browser.page import snapshot as snap
from kohakuterrarium.browser.errors import (
    ActionFailedError,
    ActionSpecError,
    BrowserTimeoutError,
    DialogOpenedError,
    DriverDisconnectedError,
    DriverError,
    LoadFailedError,
    NavigationBlockedError,
    NavigationError,
    PageClosedError,
    PageNavigatingError,
)
from kohakuterrarium.browser.network.egress import (
    blocked_reason,
    endpoint_of,
    hop_note,
    unreachable,
)
from kohakuterrarium.browser.page.observe import Observation
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.network.policy import NetworkPolicy
from kohakuterrarium.browser.driver.protocol import NavResponse
from kohakuterrarium.browser.network.proxy import EgressRecord
from kohakuterrarium.browser.session.types import (
    HISTORY_STEPS,
    NO_CONTENT,
    BrowserResult,
    Op,
    Stack,
)
from kohakuterrarium.browser.secrets import SecretStore, without_login
from kohakuterrarium.browser.settle import settle
from kohakuterrarium.browser.shown.tidy import Tidy
from kohakuterrarium.browser.tabs import Tab, TabRegistry

_NONE_LEFT = {"back": "earlier", "forward": "later"}


class SessionNavigationMixin:
    """``navigate`` and ``snapshot``; stateless beyond the parts it reads."""

    options: BrowserOptions
    policy: NetworkPolicy
    settle_grace: float
    # owned by SessionLifecycleMixin
    _tabs: TabRegistry
    _stack: Stack | None
    _nav_urls: dict[str, list[str]]
    # owned by SessionObserveMixin
    _blocked: list[EgressRecord]
    _last: dict[str, Observation]
    _secrets: SecretStore

    async def navigate(
        self,
        url: str | None = None,
        *,
        action: str | None = None,
        tab_id: str | None = None,
    ) -> BrowserResult:
        """Open ``url`` or go ``back`` / ``forward`` / ``reload``; header plus compact snapshot.

        A failure the page or network caused is an ``is_error`` result; a URL
        the network policy refuses raises ``NavigationBlockedError``.
        """
        if (url is None) == (action is None):
            raise ActionSpecError("give either url or action (back, forward or reload)")
        if action is not None and action not in HISTORY_STEPS:
            raise ActionSpecError(f"action must be one of {', '.join(HISTORY_STEPS)}")
        if url is not None:
            url = self._check_url(url)
        async with self._operation(steps=True) as op:
            self.steps.begin("open" if url else action, self._redact(url or ""))
            if self._dialogs.pending is not None:
                return self._pending_result(op)
            if url is not None and tab_id is None and self._tabs.active is None:
                tab = await self._open_tab()
            else:
                tab = self._tabs.get(tab_id)
            op.tab = tab
            return await self._go(op, tab, url, action)

    async def _go(
        self, op: Op, tab: Tab, url: str | None, action: str | None
    ) -> BrowserResult:
        """Load ``url`` (or run the history ``action``) in ``tab`` and read the result."""
        self._buffer_blocked()
        self._nav_event(tab).clear()
        self._nav_urls[tab.id] = []
        try:
            await self._load(tab, url, action)
        except DialogOpenedError:
            return self._dialog_result(tab, op)
        except LoadFailedError as exc:
            return self._error_result(tab, op, f"Navigation failed: {exc}.", exc.detail)
        await self._settle_tab(tab)
        try:
            obs = await self._observe(tab)
        except DialogOpenedError:
            return self._dialog_result(tab, op)
        except PageNavigatingError as exc:
            return self._error_result(tab, op, f"Page not read: {exc}.", "")
        rendered = await self._page_view(obs, op)
        return await self._page_result(tab, obs, op, rendered)

    async def _open_in(self, tab: Tab, url: str) -> str:
        """Open ``url`` as one action of a list; what is to be said about it."""
        url = self._check_url(url)
        self._nav_urls[tab.id] = []
        response = await self._load(tab, url, None)
        return "it is a download; the page stays" if response.download else ""

    def _stays_in_pdf(self, tab: Tab, url: str) -> bool:
        """Whether ``url`` is another place in the PDF that ``tab`` shows."""
        last = self._last.get(tab.id)
        url = without_login(url)
        return (
            last is not None
            and last.pdf
            and url != tab.page.url
            and urldefrag(url).url == urldefrag(tab.page.url).url
        )

    async def _load(self, tab: Tab, url: str | None, action: str | None) -> NavResponse:
        """Load ``url``, or run the history ``action``, in ``tab``.

        ``NavigationBlockedError`` when the network policy refused it or a page on the
        way, ``LoadFailedError`` when the page or the network did not answer.
        """
        target = url or f"{action} in {tab.id}"
        timeout = self.options.nav_timeout_s
        mark = self._stack.proxy.mark()
        try:
            if url is not None:
                again = self._stays_in_pdf(tab, url)
                response = await self._call(
                    tab, lambda: tab.page.goto(url, timeout), timeout, f"loading {url}"
                )
                if again:
                    # the PDF viewer goes to a page only when it starts
                    await self._call(
                        tab,
                        lambda: tab.page.history("reload", timeout),
                        timeout,
                        f"loading {url}",
                    )
            else:
                response = await self._call(
                    tab, lambda: tab.page.history(action, timeout), timeout, target
                )
        except (BrowserTimeoutError, TimeoutError):
            self._raise_if_blocked(target, mark, tab, None)
            raise BrowserTimeoutError(
                f"loading {target} did not finish within {timeout:g} s; take a "
                "snapshot to see how far it got"
            ) from None
        except (DriverDisconnectedError, PageClosedError):
            raise
        except DriverError as exc:
            self._raise_if_blocked(target, mark, tab, None)
            said = f"loading {target} failed ({exc})"
            raise LoadFailedError(said, detail=exc.detail) from None
        if response is None:
            raise NavigationError(
                f"there is no {_NONE_LEFT[action]} page in this tab's history"
            )
        self._raise_if_blocked(target, mark, tab, response)
        unreachable = self._unreachable(mark, response)
        if unreachable:
            raise LoadFailedError(f"loading {target} failed ({unreachable})")
        return response

    def _check_url(self, url: str) -> str:
        """The stripped URL, or ``NavigationBlockedError`` when the policy refuses it outright."""
        if not isinstance(url, str) or not url.strip():
            raise ActionSpecError("url must be a non-empty URL")
        url = url.strip()
        self._secrets.learn_login(url)
        decision = self.policy.check_url(url)
        if not decision:
            raise NavigationBlockedError(
                self._redact(f"cannot open {url}: {decision.reason}")
            )
        return url

    def _blocked_hops(self, urls: list[str], mark: int, tab: Tab) -> list[EgressRecord]:
        """Blocked proxy records since ``mark`` for the tab's main-frame chain, taken out.

        The chain is ``urls`` plus the hops the tab reported since its last
        reset. Only records whose host and port match a URL on the chain
        count; the rest stay buffered for the usual blocked-requests report.
        """
        if self._stack is None:
            return []
        chain = {
            hop
            for hop in map(endpoint_of, [*urls, *self._nav_urls.get(tab.id, ())])
            if hop[0]
        }
        blocked = [
            r
            for r in self._stack.proxy.since(mark)
            if r.blocked and (r.host, r.port) in chain
        ]
        if blocked:
            self._buffer_blocked()
            self._blocked = [
                r for r in self._blocked if not any(r is b for b in blocked)
            ]
        return blocked

    def _raise_if_blocked(
        self, target: str, mark: int, tab: Tab, response: NavResponse | None
    ) -> None:
        """Raise ``NavigationBlockedError`` when the proxy blocked a hop of this navigation."""
        urls = [target] if response is None else [target, response.url]
        blocked = self._blocked_hops(urls, mark, tab)
        if not blocked:
            return
        record = blocked[-1]
        hop = hop_note(record, target)
        raise NavigationBlockedError(
            self._redact(
                f"loading {target} was blocked by the browser network policy{hop}: "
                f"{blocked_reason(record, self.policy)}"
            )
        )

    def _unreachable(self, mark: int, response: NavResponse) -> str:
        """Why the proxy could not reach the final host, when it recorded so; else empty."""
        return unreachable(
            self._stack.proxy.since(mark), response.url, response.blocked
        )

    async def _settle_tab(self, tab: Tab) -> None:
        event = self._nav_event(tab)
        try:
            await settle(tab.page, event, grace=self.settle_grace)
        finally:
            event.clear()

    async def snapshot(
        self,
        *,
        ref: str | None = None,
        depth: int | None = None,
        query: str | None = None,
        interactive: bool = False,
        start: int = 1,
        boxes: bool = False,
        tab_id: str | None = None,
    ) -> BrowserResult:
        """The current page as a filtered snapshot capped at ``snapshot_max_chars``.

        ``start`` is the line to begin at. ``boxes`` adds each element's
        ``[box=x,y,w,h]`` in viewport CSS pixels.
        """
        if depth is not None and (
            isinstance(depth, bool) or not isinstance(depth, int) or depth < 1
        ):
            raise ActionSpecError("depth must be a whole number of at least 1")
        how = Tidy(
            whole=bool(ref or query or interactive), inline=not (ref or interactive)
        )
        async with self._operation() as op:
            if self._dialogs.pending is not None:
                return self._pending_result(op)
            tab = op.tab = self._tabs.get(tab_id)
            try:
                obs = await self._observe(tab, boxes)
            except PageNavigatingError as exc:
                return self._error_result(tab, op, f"Snapshot not taken: {exc}.", "")
            try:
                rendered = await self._render(
                    snap.add_boxes(obs.nodes, obs.boxes) if boxes else obs.nodes,
                    how=None if boxes else how,
                    ref=ref,
                    depth=depth,
                    query=query,
                    interactive=interactive,
                    start=start,
                    max_chars=self.options.snapshot_max_chars,
                )
            except snap.UnknownRefError:
                raise ActionFailedError(
                    f"ref {ref} is not on the page now; take a snapshot without ref "
                    "to see current refs"
                ) from None
            if not rendered.text and query:
                rendered = snap.Rendered(f"(nothing matches {query!r})", 0, 0, 0, {})
            elif not rendered.text and rendered.total_lines:
                said = f"(there are {rendered.total_lines} lines; none at {start})"
                rendered = snap.Rendered(said, 0, 0, 0, {})
            empty = "(no interactive elements)" if interactive else NO_CONTENT
            return await self._page_result(tab, obs, op, rendered, empty)
