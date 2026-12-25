"""Doing a batch: one action after the other, repeats, and where it ends."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from typing import Any, Protocol

from kohakuterrarium.browser.actions.cover import raise_covered
from kohakuterrarium.browser.actions.effect import Watch
from kohakuterrarium.browser.actions.find import (
    LOOK_AGAIN_S,
    Finder,
    NotThereError,
    find,
    control_holds,
)
from kohakuterrarium.browser.actions.kinds import (
    LONG_LIST_S,
    Action,
    Condition,
    Control,
)
from kohakuterrarium.browser.actions.report import (
    DONE,
    FAILED,
    PENDING,
    SKIPPED,
    BatchReport,
    Outcome,
)
from kohakuterrarium.browser.actions.tick import tick
from kohakuterrarium.browser.driver.protocol import PageDriver
from kohakuterrarium.browser.errors import (
    ActionFailedError,
    DialogOpenedError,
    DialogPendingError,
    DriverDisconnectedError,
    DriverTimeoutError,
    NotFileInputError,
    PageClosedError,
)
from kohakuterrarium.browser.tasks import discard
from kohakuterrarium.errors import KTError

# An action that has not ended after this long hangs, whatever it waits for.
HUNG_S = 60.0
HUNG_SLOW_ACTIONS = 3
HUNG_MARGIN_S = 10.0
SLOW_KEY_S = 0.05
# How long a text that a round may have brought is looked for.
TEXT_NOW_S = 0.3
# What is gone must stay so for this long, as a page may just be loading.
STILL_GONE_S = 0.3
# The same at the end of a repeat, where a button is often hidden while it works.
ENDED_S = 1.5


class ActionContext(Finder, Protocol):
    """What :func:`run_batch` needs from the session for one tab."""

    page: PageDriver
    timeout: float
    nav_timeout: float
    files: Sequence[str]

    def begin(self, action: Action) -> str:
        """``action`` comes next; why it may not, or ``""``."""
        ...

    def require_no_dialog(self) -> None:
        """Raise ``DialogPendingError`` while a dialog waits for an answer."""
        ...

    async def type_secret(self, name: str, ref: str) -> None:
        """Type secret ``name`` into ``ref``, judged by that element's own document.

        ``ActionFailedError`` unless that document is on one of the secret's origins.
        """
        ...

    async def check_ref(self, ref: str) -> str:
        """The ref to act on: ``ref``, or the one its control has on the page as it is now.

        ``ActionFailedError`` when it is not known, names something else, or no control
        is surely the same.
        """
        ...

    async def on_page(self, ref: str) -> bool:
        """Whether an element with this ref is there now."""
        ...

    async def cover_of(self, ref: str) -> str:
        """What lies over the element where it would be clicked; empty for nothing."""
        ...

    async def watch(self, ref: str | None) -> Watch | None:
        """Look at the page before keys go to ``ref`` or the focus; ``None`` if it cannot."""
        ...

    async def open(self, url: str) -> str:
        """Load an address the way ``browser_navigate`` does; what is to be said of it."""
        ...

    async def call(
        self, operation: Callable[[], Awaitable[Any]], timeout: float
    ) -> Any:
        """Run one driver call, bounded, raising ``DialogOpenedError`` if a dialog interrupts it."""
        ...

    async def settle(self) -> None: ...

    async def answer_dialog(self, accept: bool, text: str | None) -> str: ...

    async def pause(self, seconds: float) -> None:
        """Sleep, raising ``DialogOpenedError`` early if a dialog opens meanwhile."""
        ...

    def action_done(self, top: int) -> None:
        """Called after every executed action, before settling.

        ``top`` is the index of the action of the call that it is or lies in.
        """
        ...

    def blocked_landing(self) -> str | None:
        """After an action settled: why its main-frame landing was blocked, else ``None``."""
        ...


def hung_after_s(action_timeout: float) -> float:
    """Seconds after which an action hangs, besides the time it asked for itself."""
    return max(HUNG_S, HUNG_SLOW_ACTIONS * (action_timeout + HUNG_MARGIN_S))


class _Stopped(Exception):
    """The batch ends at the action being done; ``status`` is failed or pending."""

    def __init__(
        self,
        status: str,
        reason: str,
        detail: str = "",
        *,
        lost: bool = False,
        not_there: bool = False,
    ) -> None:
        super().__init__(reason)
        self.status, self.reason, self.detail = status, reason, detail
        self.lost, self.not_there = lost, not_there


async def run_batch(
    actions: Sequence[Action],
    ctx: ActionContext,
    hung_s: float | None = None,
    list_s: float = LONG_LIST_S,
) -> BatchReport:
    """Run ``actions`` in order; stop at the first failure or interrupting dialog.

    An action whose main-frame navigation the network policy blocked is a
    failure too, and so is one that has not ended after ``hung_s`` (default
    :func:`hung_after_s`) or that runs when the list has taken ``list_s``.
    """
    batch = _Batch(ctx, hung_after_s(ctx.timeout) if hung_s is None else hung_s, list_s)
    outcomes: list[Outcome] = []
    stop: _Stopped | None = None
    for action in actions:
        if stop is not None:
            outcomes.append(Outcome(action, SKIPPED))
            continue
        try:
            reason = await batch.do(action, action.index, f"{action.index + 1}")
        except _Stopped as exc:
            stop = exc
            outcomes.append(Outcome(action, exc.status, exc.reason, exc.detail))
        else:
            outcomes.append(Outcome(action, DONE, reason))
    return BatchReport(outcomes, stop is not None and stop.lost)


class _Batch:
    """The actions of one call; each has its own time, and all of them have ``list_s``."""

    def __init__(self, ctx: ActionContext, hung_s: float, list_s: float) -> None:
        self._ctx = ctx
        self._hung_s, self._list_s = hung_s, list_s
        self._end = asyncio.get_running_loop().time() + list_s

    async def do(self, action: Action, top: int, where: str) -> str:
        """Do one action, the ``top``-th of the call or inside that; its short report."""
        if action.kind == "repeat":
            return await self._repeat(action, top, where)
        ctx = self._ctx
        refused = ctx.begin(action)
        if refused:
            raise _Stopped(FAILED, f"not started: {refused}")
        if action.kind != "dialog":
            self._require_no_dialog()
        reason = await self._in_time(lambda: execute(action, ctx), action)
        ctx.action_done(top)
        if action.kind != "wait":
            await ctx.settle()
        blocked = ctx.blocked_landing()
        if blocked:
            raise _Stopped(FAILED, blocked)
        return reason

    def _require_no_dialog(self) -> None:
        """End the batch as pending when a dialog opened since the action before."""
        try:
            self._ctx.require_no_dialog()
        except DialogPendingError as exc:
            raise _Stopped(PENDING, f"not started: {exc}") from exc

    async def _repeat(self, action: Action, top: int, where: str) -> str:
        for number in range(1, action.times + 1):
            for step in action.steps:
                at = f"{where}.{number}.{step.index + 1}"
                try:
                    await self.do(step, top, at)
                except _Stopped as exc:
                    # a page may reach the end only after the last look at it
                    late = exc.not_there and number > 1 and step.index == 0
                    if late and await self._ends(action):
                        return f"held after round {number - 1}"
                    if step.kind != "repeat":
                        exc.reason = f"at {at} {step.label}: {exc.reason}"
                    raise
            if await self._ends(action):
                return f"held after round {number}"
        if action.until is not None:
            raise _Stopped(FAILED, f"still not so after {_rounds(action.times)}")
        return _rounds(action.times)

    async def _ends(self, action: Action) -> bool:
        """Whether what the repeat goes on until holds now."""
        until = action.until
        return until is not None and await self._in_time(
            lambda: holds(until, self._ctx, ENDED_S), action
        )

    async def _in_time(
        self, operation: Callable[[], Awaitable[Any]], action: Action
    ) -> Any:
        """Run ``operation`` before the deadline; every failure ends the batch."""
        try:
            return await self._by_deadline(operation, action)
        except DialogOpenedError as exc:
            raise _Stopped(PENDING, str(exc)) from exc
        except (DriverDisconnectedError, PageClosedError) as exc:
            lost = isinstance(exc, DriverDisconnectedError)
            reason = "the browser closed unexpectedly" if lost else "the tab was closed"
            raise _Stopped(FAILED, reason, lost=lost) from exc
        except KTError as exc:
            detail = _hide_typed(getattr(exc, "detail", ""), action)
            raise _Stopped(
                FAILED,
                _reason(exc, action),
                detail,
                not_there=isinstance(exc, NotThereError),
            ) from exc

    async def _by_deadline(
        self, operation: Callable[[], Awaitable[Any]], action: Action
    ) -> Any:
        remaining = self._end - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise ActionFailedError(
                f"not started: the list has run for {self._list_s:g} s, which is its limit"
            )
        opens = self._ctx.nav_timeout if action.kind == "open" else 0
        own = self._hung_s + opens + (action.timeout or action.seconds or 0)
        task = asyncio.ensure_future(operation())
        try:
            done, _ = await asyncio.wait({task}, timeout=min(own, remaining))
        except asyncio.CancelledError:
            discard(task)
            raise
        if task in done:
            return task.result()
        discard(task)
        await asyncio.wait({task})
        if own < remaining:
            raise ActionFailedError(f"it hung: it had not ended after {own:g} s")
        raise ActionFailedError(
            f"the list reached its limit of {self._list_s:g} s while this action ran"
        )


def _rounds(count: int) -> str:
    return f"{count} round{'' if count == 1 else 's'}"


def _reason(exc: BaseException, action: Action) -> str:
    text = str(exc) or type(exc).__name__
    if isinstance(exc, DriverTimeoutError) and "timed out" not in text.lower():
        text = f"timed out: {text}"
    return _hide_typed(text, action)


def _hide_typed(text: str, action: Action) -> str:
    if text and action.text and len(action.text) >= 4:
        return text.replace(action.text, "[typed text]")
    return text


async def execute(action: Action, ctx: ActionContext) -> str:
    """Carry out one action; returns a short detail for the report."""
    if action.kind == "dialog":
        return await ctx.answer_dialog(action.accept, action.text)
    if action.kind == "open":
        return await ctx.open(action.url)
    if action.control is not None:
        return await _do(replace(action, ref=await _found(action.control, ctx)), ctx)
    now = {
        field: await ctx.check_ref(ref)
        for field, ref in (("ref", action.ref), ("to", action.to))
        if ref is not None
    }
    again = [
        f"{'found' if field == 'ref' else 'its end found'} again as {ref}"
        for field, ref in now.items()
        if ref != getattr(action, field)
    ]
    said = await _do(replace(action, **now), ctx)
    return "; ".join([*again, *([said] if said else [])])


async def _do(action: Action, ctx: ActionContext) -> str:
    """Carry out one action whose refs are on the page now."""
    page, t = ctx.page, ctx.timeout
    match action.kind:
        case "click":
            count = 2 if action.double else 1
            options = {
                "button": action.button,
                "click_count": count,
                "modifiers": action.modifiers,
                "timeout": t,
            }
            if action.ref is None:
                await ctx.call(lambda: page.click_at(action.x, action.y, **options), t)
            else:
                await _reach(action.ref, ctx, lambda: page.click(action.ref, **options))
            return ""
        case "type":
            return await _type_text(action, ctx)
        case "select":
            chosen = await ctx.call(
                lambda: page.select(action.ref, action.values, t), t
            )
            return f"{len(chosen)} option{'' if len(chosen) == 1 else 's'} selected"
        case "check":
            return await tick(action.ref, action.checked, ctx)
        case "press":
            return await _press(action.ref, action.key, ctx)
        case "hover" if action.ref is None:
            await ctx.call(lambda: page.hover_at(action.x, action.y, t), t)
            return ""
        case "hover":
            await _reach(action.ref, ctx, lambda: page.hover(action.ref, t))
            return ""
        case "scroll":
            if action.ref is not None:
                await ctx.call(lambda: page.scroll_into_view(action.ref, t), t)
            else:
                at = None if action.x is None else (action.x, action.y)
                await ctx.call(lambda: page.wheel(action.dx, action.dy, t, at), t)
            return ""
        case "drag" if action.ref is not None and action.to is not None:
            await ctx.call(lambda: page.drag(action.ref, action.to, t), t)
            return ""
        case "drag":
            start = action.ref or (action.x, action.y)
            end = action.to or (action.to_x, action.to_y)
            await ctx.call(lambda: page.drag_between(start, end, t), t)
            return ""
        case "upload":
            return await _upload(action, ctx)
    return await _wait_action(action, ctx)


async def _reach(
    ref: str, ctx: ActionContext, operation: Callable[[], Awaitable[Any]]
) -> None:
    """Do what needs the pointer on ``ref``; when it cannot get there, say what is over it."""
    try:
        await ctx.call(operation, ctx.timeout)
    except DriverTimeoutError as exc:
        await raise_covered(ref, ctx)
        raise exc


async def _found(control: Control, ctx: ActionContext) -> str:
    """The ref of ``control``, found again when the page changed right after."""
    clock = asyncio.get_running_loop().time
    until = clock() + ctx.timeout
    while True:
        ref = await find(control, ctx, ctx.timeout, until)
        try:
            await ctx.check_ref(ref)
        except ActionFailedError:
            if clock() >= until:
                raise
            await ctx.pause(LOOK_AGAIN_S)
        else:
            return ref


async def _press(ref: str | None, key: str, ctx: ActionContext) -> str:
    """Press ``key``; what is to be said when nothing is seen of it."""
    watch = await ctx.watch(ref)
    await ctx.call(lambda: ctx.page.press(ref, key, ctx.timeout), ctx.timeout)
    return await watch.pressed() if watch is not None else ""


async def _type_text(action: Action, ctx: ActionContext) -> str:
    page, t = ctx.page, ctx.timeout
    value = action.text or ""
    shows = bool(action.secret or value.strip())
    watch = await ctx.watch(action.ref) if shows else None
    if action.secret:
        await ctx.type_secret(action.secret, action.ref)
    elif action.ref is None:
        slow = t + len(value) * SLOW_KEY_S
        await ctx.call(lambda: page.type_text(None, value, slow), slow)
    elif action.slowly:
        slow = t + len(value) * SLOW_KEY_S
        await ctx.call(lambda: page.fill(action.ref, "", t), t)
        await ctx.call(lambda: page.type_text(action.ref, value, slow), slow)
    else:
        await ctx.call(lambda: page.fill(action.ref, value, t), t)
    notes = []
    if watch is not None:
        notes.append(await watch.typed(None if action.secret else value))
    if action.submit:
        notes.append(await _press(action.ref, "Enter", ctx))
    what = f"secret {action.secret}" if action.secret else f"{len(value)} characters"
    if action.ref is None:
        what += " where the focus was"
    said = f"typed {what}" + (" and pressed Enter" if action.submit else "")
    return "; ".join([said, *filter(None, notes)])


async def _upload(action: Action, ctx: ActionContext) -> str:
    page, t = ctx.page, ctx.timeout
    paths = [ctx.files[i] for i in action.files]
    said = f"{len(paths)} file{'' if len(paths) == 1 else 's'}"
    if action.ref is None:
        place = (action.x, action.y)
        await ctx.call(lambda: page.drop_files(place, paths, t), t)
        return f"{said} dropped"
    try:
        await ctx.call(lambda: page.set_input_files(action.ref, paths, t), t)
    except NotFileInputError:
        return await _choose_or_drop(action.ref, paths, said, ctx)
    return f"{said} attached"


async def _choose_or_drop(
    ref: str, paths: list[str], said: str, ctx: ActionContext
) -> str:
    """Files for what is no file input: in the dialog it opens, or dropped on it."""
    page, t = ctx.page, ctx.timeout
    try:
        await ctx.call(lambda: page.choose_files(ref, paths, t), t)
    except DriverTimeoutError as exc:
        try:
            await ctx.call(lambda: page.drop_files(ref, paths, t), t)
        except NotFileInputError:
            raise ActionFailedError(
                "a click on it opened no file dialog, and it takes no dropped files"
            ) from exc
        return f"{said} dropped"
    return f"{said} chosen via the file dialog"


async def _wait_action(action: Action, ctx: ActionContext) -> str:
    until = action.until
    if until is None:
        await ctx.pause(action.seconds)
        return ""
    seconds = action.timeout or ctx.timeout
    if until.text is not None:
        there = await _text(until, ctx, seconds)
    else:
        clock = asyncio.get_running_loop().time
        end = clock() + seconds
        while not (there := await holds(until, ctx)) and clock() < end:
            await ctx.pause(LOOK_AGAIN_S)
    if there:
        return ""
    what = "the text" if until.control is None else "it"
    if until.gone:
        raise ActionFailedError(f"{what} is still there after {seconds:g} s")
    raise NotThereError(f"{what} did not appear within {seconds:g} s")


async def holds(
    until: Condition, ctx: ActionContext, gone_for: float = STILL_GONE_S
) -> bool:
    """Whether ``until`` holds now; what is gone is watched for ``gone_for`` seconds."""
    clock = asyncio.get_running_loop().time
    end = clock() + gone_for
    while await _holds_once(until, ctx):
        if not until.gone or clock() >= end:
            return True
        await ctx.pause(LOOK_AGAIN_S)
    return False


async def _holds_once(until: Condition, ctx: ActionContext) -> bool:
    if until.control is not None:
        return await control_holds(until.control, until.gone, ctx)
    return await _text(until, ctx, TEXT_NOW_S)


async def _text(until: Condition, ctx: ActionContext, seconds: float) -> bool:
    """Whether the text is there, or gone, within ``seconds``."""
    page = ctx.page
    try:
        await ctx.call(
            lambda: page.wait_for_text(until.text, gone=until.gone, timeout=seconds),
            seconds,
        )
    except DriverTimeoutError:
        return False
    return True
