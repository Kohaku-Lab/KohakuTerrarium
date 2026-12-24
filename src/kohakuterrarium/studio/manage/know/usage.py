"""``kt_look`` at 'usage': tokens and money of the last days, and what plans have left."""

import asyncio
from datetime import datetime

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.usage.plans import plans_left
from kohakuterrarium.studio.usage.report import DAYS, days_of, report, said
from kohakuterrarium.studio.usage.spent import spent, start_of_day


async def in_short(reach: Reach) -> str:
    """Today and the last days in one line."""
    now = datetime.now().astimezone()
    found = await asyncio.to_thread(spent, reach.session_dirs, now, DAYS)
    return (
        f"today {said(found.total(start_of_day(now)))}; "
        f"last {DAYS} days {said(found.total())}"
    )


async def usage(reach: Reach, name: str) -> str:
    """The use of the last ``name`` days, 7 when it is empty, and what is left of plans."""
    days = days_of(name)
    if days is None:
        raise NotFoundError(
            f"No usage {name!r}. at='usage' has the last {DAYS} days, "
            "at='usage/30' the last 30"
        )
    now = datetime.now().astimezone()
    found, plans = await asyncio.gather(
        asyncio.to_thread(spent, reach.session_dirs, now, days), plans_left()
    )
    return report(found, plans, now, days)


__all__ = ["in_short", "usage"]
