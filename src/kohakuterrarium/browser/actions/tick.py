"""Ticking a box, also on a page that draws the box anew when it is ticked."""

import asyncio
from typing import Any, Protocol

from kohakuterrarium.browser.actions.cover import Reaching, raise_covered
from kohakuterrarium.browser.actions.find import LOOK_AGAIN_S, Finder, Look
from kohakuterrarium.browser.actions.stand import Stand, stands
from kohakuterrarium.browser.errors import (
    ActionFailedError,
    DriverDisconnectedError,
    DriverError,
    DriverTimeoutError,
    PageClosedError,
)
from kohakuterrarium.browser.page.snapshot import BOX_ROLES

# How long a box that is gone may take to come back.
BACK_S = 2.0


class Ticking(Finder, Reaching, Protocol):
    """What :func:`tick` needs from the session."""

    page: Any
    timeout: float

    async def on_page(self, ref: str) -> bool: ...


async def tick(ref: str, wanted: bool, ctx: Ticking) -> str:
    """Bring the box ``ref`` into the ``wanted`` state; what became of it.

    What the page shows decides, not the element that was pressed: many pages put a
    new one in its place. The box is pressed once at most.
    """
    done = "checked" if wanted else "unchecked"
    looked = await ctx.look()
    failed: DriverError | None = None
    try:
        await ctx.call(
            lambda: ctx.page.set_checked(ref, wanted, ctx.timeout), ctx.timeout
        )
    except (DriverDisconnectedError, PageClosedError):
        raise
    except DriverError as exc:
        failed = exc
    there = await ctx.on_page(ref)
    if there and failed is None:
        return done
    if there and isinstance(failed, DriverTimeoutError):
        await raise_covered(ref, ctx)
        raise failed
    box = next((one for one in stands(looked.nodes) if one.node.ref == ref), None)
    state = None
    if box is not None:
        alone = sum(_alike(one, box) for one in stands(looked.nodes)) == 1
        state = await _comes_to(box, alone, wanted, ctx)
    if state is wanted:
        return f"{done}; the page drew it anew"
    if state is not None:
        shown = "still ticked" if state else "still not ticked"
        raise ActionFailedError(f"the page shows it {shown} afterwards") from failed
    if there and failed is not None:
        raise failed
    raise ActionFailedError(
        "the box went from the page while it was ticked; see below what is there now"
    ) from failed


async def _comes_to(box: Stand, alone: bool, wanted: bool, ctx: Ticking) -> bool | None:
    """The state the page shows ``box`` in, waiting for the ``wanted`` one."""
    clock = asyncio.get_running_loop().time
    start = clock()
    while True:
        state = _state(box, alone, await ctx.look())
        taken = clock() - start
        if state is wanted or taken >= (BACK_S if state is None else ctx.timeout):
            return state
        await ctx.pause(LOOK_AGAIN_S)


def _state(box: Stand, alone: bool, look: Look) -> bool | None:
    """Whether ``box`` is ticked; ``None`` when it cannot be told from others."""
    alike = [one for one in stands(look.nodes) if _alike(one, box)]
    found = [one for one in alike if one.rows == box.rows]
    if not found and alone:
        found = alike
    if len(found) != 1 or found[0].node.role not in BOX_ROLES:
        return None
    node = found[0].node
    return node.has_attr("checked") and node.attr("checked") != "mixed"


def _alike(one: Stand, other: Stand) -> bool:
    return one.node.fingerprint == other.node.fingerprint
