"""``act``: run an actions batch on one tab and report statuses plus the page delta.

Status lines (outside the wrapper) carry the action index, kind, ref,
status and a fixed reason; page-derived detail goes inside the wrapper as
``Action N: …`` lines.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.browser.page import results as fmt
from kohakuterrarium.browser.page import snapshot as snap
from kohakuterrarium.browser.actions.cover import COVER_JS, told_cover
from kohakuterrarium.browser.actions.effect import Watch, watching
from kohakuterrarium.browser.actions.find import Look, find_again
from kohakuterrarium.browser.actions.kinds import Action
from kohakuterrarium.browser.actions.parse import parse_actions
from kohakuterrarium.browser.actions.report import (
    DONE,
    FAILED,
    BatchReport,
    format_details,
    format_report,
)
from kohakuterrarium.browser.actions.run import run_batch
from kohakuterrarium.browser.actions.stand import View
from kohakuterrarium.browser.dialogs import DialogManager
from kohakuterrarium.browser.errors import (
    BrowserError,
    ActionFailedError,
    BrowserTimeoutError,
    ContextDestroyedError,
    DialogOpenedError,
    DriverDisconnectedError,
    DriverError,
    PageClosedError,
    PageNavigatingError,
    RefGoneError,
)
from kohakuterrarium.browser.page.observe import Observation, blocked_reason, origin_of
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.page.refs import RefBook
from kohakuterrarium.browser.secrets import SecretStore, web_origin
from kohakuterrarium.browser.network.proxy import EgressRecord
from kohakuterrarium.browser.session.live import OVERTAKEN, TAKEN_OVER
from kohakuterrarium.browser.session.navigation import endpoint_of
from kohakuterrarium.browser.session.types import (
    LOST_CRASH,
    NO_CONTENT,
    PAGE_TEXT_MAX_CHARS,
    BrowserResult,
    Op,
)
from kohakuterrarium.browser.settle import settle
from kohakuterrarium.browser.tabs import Tab, TabRegistry
from kohakuterrarium.screen.control import USER

if TYPE_CHECKING:
    from kohakuterrarium.browser.session.assembly import BrowserSession


# A page of which this share of the lines is new is shown as a new one.
MOSTLY_NEW = 0.5


class ActContext:
    """The ``ActionContext`` of one ``act`` call on one tab."""

    def __init__(
        self,
        session: "BrowserSession",
        tab: Tab,
        files: Sequence[str],
        seen: Observation | None,
        refusal: str = "",
    ) -> None:
        self.page = tab.page
        self.timeout = session.options.action_timeout_s
        self.files = files
        self._session = session
        self._tab = tab
        self._refusal = refusal
        # how the page is now, as long as nothing was done since it was read
        self._now = seen
        self._fresh = seen.fresh if seen is not None else None
        self._top = 0
        self._seen = session._nav_counts.get(tab.id, 0)
        self._mark = session._stack.proxy.mark()
        self._docs: dict[str, Any] = {}
        self._looked: Look | None = None
        self.nav_timeout = session.options.nav_timeout_s
        self.navigated_at: int | None = None
        session._nav_event(tab).clear()

    def _note_navigation(self) -> None:
        """Remember the action of the call during which the main frame first navigated."""
        if self.navigated_at is None and self._session._nav_urls.get(self._tab.id):
            self.navigated_at = self._top

    def begin(self, action: Action) -> str:
        if self._refusal:
            return self._refusal
        if self._session.control.holder == USER:
            return TAKEN_OVER
        self._session.steps.begin(**self._told(action))
        return ""

    def _told(self, action: Action) -> dict[str, Any]:
        """``action`` for the user who watches; of what is typed only the length."""
        name = action.control.name if action.control else ""
        if action.ref:
            name = self._session._refs.name_of(self._tab.id, action.ref)
        more: dict[str, Any] = {}
        match action.kind:
            case "open":
                name = action.url or ""
            case "type":
                more["length"] = len(action.text or "")
            case "press":
                # single characters may be typed text too
                name = "" if len(action.key or "") == 1 else action.key or ""
        target = self._session._redact(name, self._tab)
        return {"kind": action.kind, "target": target, **more}

    def require_no_dialog(self) -> None:
        self._session._dialogs.require_none()

    async def type_secret(self, name: str, ref: str) -> None:
        secrets = self._session._secrets
        value = secrets.resolve(name)
        timeout = self.timeout

        def allow(url: str) -> bool:
            return secrets.allows(name, web_origin(url))

        url = await self.call(
            lambda: self.page.type_checked(ref, value, allow, timeout=timeout),
            timeout,
        )
        origin = web_origin(url)
        if not secrets.allows(name, origin):
            where = (
                f"{ref} is on {origin}"
                if origin is not None
                else f"the origin of the frame holding {ref} could not be read"
            )
            raise ActionFailedError(
                f"refused: secret {name} may be typed only into "
                f"{', '.join(secrets.origins(name))}; {where}"
            )

    async def check_ref(self, ref: str) -> str:
        try:
            await self._judge(ref)
        except RefGoneError as exc:
            again = await find_again(ref, self, exc)
            await self._judge(again)
            return again
        return ref

    async def _judge(self, ref: str) -> None:
        if self._fresh is None:
            self._fresh = await self._session._fresh_refs(self._tab)
        await self._session._check_ref(self._tab, ref, self._fresh)

    def view_of(self, ref: str) -> View | None:
        return self._session._refs.view_of(self._tab.id, ref)

    async def on_page(self, ref: str) -> bool:
        try:
            return bool(
                await self.call(
                    lambda: self.page.ref_count(ref, self.timeout), self.timeout
                )
            )
        except ContextDestroyedError:
            return False

    async def cover_of(self, ref: str) -> str:
        found = await self.call(
            lambda: self.page.evaluate(COVER_JS, ref=ref, timeout=self.timeout),
            self.timeout,
        )
        if not isinstance(found, dict):
            return ""
        told, controls = told_cover(found, (await self.look()).nodes)
        self.show(controls)
        return told

    async def watch(self, ref: str | None) -> Watch | None:
        return await watching(ref, self)

    async def open(self, url: str) -> str:
        return await self._session._open_in(self._tab, url)

    async def call(
        self, operation: Callable[[], Awaitable[Any]], timeout: float
    ) -> Any:
        return await self._session._call(self._tab, operation, timeout, "the action")

    async def pause(self, seconds: float) -> None:
        await self._session._pause(self._tab, seconds)

    async def look(self) -> Look:
        obs, self._now = self._now, None
        if obs is None:
            try:
                obs = await self._session._observe(self._tab)
            except PageNavigatingError:
                return Look("", [])
        self._fresh, self._docs = obs.fresh, obs.frame_docs
        self._looked = Look(obs.url, obs.nodes, obs.frame_docs, bool(obs.cut_from))
        return self._looked

    def show(self, nodes: Sequence[snap.Node], *, told: bool = True) -> None:
        shown = {node.ref: node.fingerprint for node in nodes if node.ref}
        view = self._looked if told else None
        self._session._refs.record(
            self._tab.id, shown, self._docs, view, within_list=True
        )

    def action_done(self, top: int) -> None:
        self._now = self._fresh = None
        self._top = top
        self._note_navigation()

    async def settle(self) -> None:
        if self._session._dialogs.pending is not None or self.page.is_closed():
            return
        event = self._session._nav_event(self._tab)
        try:
            await settle(self.page, event, grace=self._session.settle_grace)
        except PageClosedError:
            return
        finally:
            event.clear()
            self._note_navigation()

    def blocked_landing(self) -> str | None:
        """The status reason when the last action navigated the tab to a blocked landing.

        Only proxy records since the previous action count, and only when
        the tab's main frame navigated during this one.
        """
        session = self._session
        stack = session._stack
        if stack is None:
            return None
        count = session._nav_counts.get(self._tab.id, 0)
        mark, self._mark = self._mark, stack.proxy.mark()
        moved, self._seen = count > self._seen, count
        if not moved:
            return None
        blocked = session._blocked_hops([self.page.url], mark, self._tab)
        return session._blocked_reason(blocked[-1]) if blocked else None

    async def answer_dialog(self, accept: bool, text: str | None) -> str:
        dialogs = self._session._dialogs
        record = await dialogs.answer(accept, text)
        error = await dialogs.collect(record.tab_id, self.timeout)
        reason = f"{record.kind} dialog {record.outcome}"
        if isinstance(error, DriverError) and not isinstance(error, TimeoutError):
            reason += f"; the call it interrupted then failed ({error})"
        return reason


class SessionActMixin:
    """``act`` and its delta; stateless beyond the parts it reads."""

    options: BrowserOptions
    # owned by SessionLifecycleMixin
    _tabs: TabRegistry
    _refs: RefBook
    _dialogs: DialogManager
    # owned by SessionObserveMixin
    _secrets: SecretStore
    _last: dict[str, Observation]
    _nav_urls: dict[str, list[str]]
    _nav_counts: dict[str, int]

    def name_of(self, ref: str, tab_id: str | None = None) -> str:
        """What the page called the control ``ref`` when it was shown; ``""`` if unknown."""
        try:
            tab = self._tabs.get(tab_id)
        except BrowserError:
            return ""
        return self._redact(self._refs.name_of(tab.id, ref), tab)

    async def act(
        self,
        actions: Any,
        *,
        files: Sequence[str] = (),
        tab_id: str | None = None,
    ) -> BrowserResult:
        """Run an ``actions`` batch on one tab; per-action statuses plus the page delta.

        ``files`` are the absolute paths ``upload`` actions index into.
        """
        parsed = parse_actions(actions, files=files, secrets=self._secrets.names)
        for action in parsed:
            self._secrets.learn_login(action.url or "")
        async with self._operation(steps=True) as op:
            if parsed[0].kind != "dialog" and self._dialogs.pending is not None:
                return self._pending_result(op)
            opens = parsed[0].kind == "open" and tab_id is None
            if opens and self._tabs.active is None:
                tab = await self._open_tab()
            else:
                tab = self._tabs.get(tab_id)
            op.tab = tab
            mark = self._stack.proxy.mark()
            self._nav_urls[tab.id] = []
            before = known = self._last.get(tab.id)
            seen = None
            if self._dialogs.pending is None:
                try:
                    before = seen = await self._observe(tab)
                except DialogOpenedError:
                    seen = None  # the first action is reported as not started
                except PageNavigatingError as exc:
                    line = f"Actions not run: {exc}."
                    return self._error_result(tab, op, line, "")
            if known is not None and (op.overtaken or known.doc_id == before.doc_id):
                before = known
            refusal = OVERTAKEN if op.overtaken else ""
            ctx = ActContext(self, tab, files, seen, refusal)
            report = await run_batch(parsed, ctx)
            if report.lost:
                self._mark_lost(LOST_CRASH)
                text = fmt.join_sections(
                    format_report(report),
                    "The browser closed unexpectedly; its state was lost and the next "
                    "call starts a fresh browser.",
                )
                meta = self._act_meta(tab, None, report)
                return BrowserResult(self._redact(text), meta, is_error=True)
            return await self._act_result(
                tab, before, report, op, mark, ctx.navigated_at
            )

    def _act_meta(
        self, tab: Tab, obs: Observation | None, report: BatchReport
    ) -> dict[str, Any]:
        actions = [
            {
                "index": o.action.index,
                "kind": o.action.kind,
                "ref": o.action.ref,
                "status": o.status,
            }
            for o in report.outcomes
        ]
        return self._meta(tab, obs, actions=actions, ok=report.ok)

    async def _act_result(
        self,
        tab: Tab,
        before: Observation | None,
        report: BatchReport,
        op: Op,
        mark: int,
        navigated_at: int | None = None,
    ) -> BrowserResult:
        after = None
        if self._tabs.find(tab.page) is None:
            op.notes.append(f"Tab {tab.id} was closed by the page.")
        elif self._dialogs.pending is None:
            try:
                after = await self._observe(tab)
            except DialogOpenedError:
                after = None
            except PageNavigatingError:
                op.notes.append(
                    "The page was navigating when the result was read; take a "
                    "snapshot to see the new page."
                )
        blocked: list[EgressRecord] = []
        if self._nav_urls.get(tab.id):
            landed = [after.url] if after is not None else []
            blocked = self._blocked_hops(landed, mark, tab)
        if blocked:
            if report.stopped is None:
                _fail_done(report, navigated_at, self._blocked_reason(blocked[-1]))
            delta = self._blocked_line(tab, before, after, blocked[-1])
        else:
            delta = await self._delta(tab, before, after, op)
        pending = self._dialogs.pending
        if pending is not None:
            delta = fmt.join_sections(
                delta,
                fmt.format_dialogs(
                    [(pending.kind, self._redact(pending.message, tab))], pending=True
                ),
            )
        await self._await_windows(op)
        events, event_notes, opened = await self._events_text(op)
        obs = after or before
        url = obs.url if obs else tab.page.url
        landed_tab = await self._opened_tab_section(tab, opened, op, url)
        inside = fmt.join_sections(
            self._title_line(tab, obs.title) if obs else "",
            format_details(report, lambda detail: self._detail(detail, tab)),
            delta,
            events,
        )
        text = fmt.join_sections(
            self._header(tab, url),
            format_report(report),
            self._wrap(inside, tab, origin_of(url), url),
            event_notes,
            landed_tab,
            self._notes(op, after),
        )
        stopped = report.stopped
        return BrowserResult(
            self._redact(text, tab),
            self._act_meta(tab, after, report),
            is_error=stopped is not None and stopped.status == FAILED,
        )

    def _blocked_reason(self, record: EgressRecord) -> str:
        """The status reason of an action whose page the network policy blocked."""
        return (
            f"it led to {record.host}:{record.port}, which the browser network "
            f"policy blocked ({blocked_reason(record, self.policy)}); the page did "
            "not load"
        )

    def _blocked_line(
        self,
        tab: Tab,
        before: Observation | None,
        after: Observation | None,
        record: EgressRecord,
    ) -> str:
        """``Navigation blocked: <from> → <to>; the page did not load.``

        ``to`` is the chain URL the blocked ``record`` was for, so a browser
        error page that replaced it is not named instead.
        """
        landed = after.url if after else tab.page.url
        chain = [*self._nav_urls.get(tab.id, ()), landed]
        target = next(
            (u for u in chain if endpoint_of(u) == (record.host, record.port)), landed
        )
        to = self._line(target, fmt.LINE_URL, tab)
        if before is None:
            return f"Navigation blocked: {to}; the page did not load."
        start = self._line(before.url, fmt.LINE_URL, tab)
        return f"Navigation blocked: {start} → {to}; the page did not load."

    async def _opened_tab_section(
        self, tab: Tab, opened: list[Tab], op: Op, shown: str
    ) -> str:
        """The page view of a tab the batch opened that is now active, wrapped.

        ``shown`` is the URL on the result's first header line.
        """
        active = self._tabs.active
        if active is None or active is tab or active not in opened:
            return ""
        try:
            await self._settle_tab(active)
            obs = await self._observe(active)
        except (
            DialogOpenedError,
            BrowserTimeoutError,
            DriverError,
            PageNavigatingError,
        ) as exc:
            if isinstance(exc, DriverDisconnectedError):
                raise
            return f"Could not read tab {active.id} yet; take a snapshot of it."
        rendered = await self._page_view(obs, op)
        self._remember(active, rendered.fingerprints, obs)
        return fmt.join_sections(
            self._header(active, obs.url),
            self._wrap(
                fmt.join_sections(
                    self._title_line(active, obs.title),
                    f"Tab {active.id} now:",
                    rendered.text or NO_CONTENT,
                ),
                active,
                obs.origin,
                shown,
            ),
        )

    async def _delta(
        self,
        tab: Tab,
        before: Observation | None,
        after: Observation | None,
        op: Op,
    ) -> str:
        """A line diff, or the navigation line plus the page view after a new document.

        A diff that was cut, or that would name many parts that are gone, gives way
        to the page when that fits ``PAGE_TEXT_MAX_CHARS`` or is mostly new.
        """
        if after is None:
            return ""
        redact = self._redact
        if before is None or after.doc_id != before.doc_id:
            nav = ""
            if before is not None:
                nav = fmt.format_navigation(
                    redact(before.url, tab),
                    redact(after.url, tab),
                    redact(before.title, tab),
                    redact(after.title, tab),
                ) or (f"Reloaded: {self._line(after.url, fmt.LINE_URL, tab)}")
            rendered = await self._page_view(after, op)
            self._remember(tab, rendered.fingerprints, after)
            return fmt.join_sections(nav, "Page now:", rendered.text or NO_CONTENT)
        diff = await asyncio.to_thread(fmt.diff_snapshots, before.shown, after.shown)
        page = await self._page_instead(after, diff, op)
        self._remember(tab, (page or diff).fingerprints, after)
        nav = fmt.format_navigation(
            redact(before.url, tab),
            redact(after.url, tab),
            redact(before.title, tab),
            redact(after.title, tab),
        )
        if page is not None:
            moved = f" ({diff.moved} moved)" if diff.moved else ""
            summary = (
                f"Page changes: {diff.added} added, {diff.changed} changed{moved}, "
                f"{diff.removed} lines removed. Page now:"
            )
            return fmt.join_sections(nav, summary, page.text or NO_CONTENT)
        return fmt.join_sections(nav, diff.text or "No change in the page snapshot.")

    async def _page_instead(
        self, after: Observation, diff: fmt.SnapshotDiff, op: Op
    ) -> snap.Rendered | None:
        """The page when it says more than ``diff`` or the same in fewer characters."""
        if not diff.text:
            return None
        limit = min(PAGE_TEXT_MAX_CHARS, self.options.snapshot_max_chars)
        page = await self._render(after.shown, max_chars=limit)
        if not page.cut_lines:
            told = not diff.truncated and diff.gone <= fmt.GONE_SHOWN
            return None if told and len(diff.text) <= len(page.text) else page
        mostly_new = diff.truncated and diff.added > page.total_lines * MOSTLY_NEW
        return await self._page_view(after, op) if mostly_new else None


def _fail_done(report: BatchReport, index: int | None, reason: str) -> None:
    """Turn the done action at ``index`` (else the last done one) into a failure."""
    done = [i for i, o in enumerate(report.outcomes) if o.status == DONE]
    if not done:
        return
    i = index if index in done else done[-1]
    report.outcomes[i] = replace(report.outcomes[i], status=FAILED, reason=reason)
