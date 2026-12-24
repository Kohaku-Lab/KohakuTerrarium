"""``kt usage``: what the sessions of this computer used and cost."""

import argparse
import asyncio
import sys
from datetime import datetime

from kohakuterrarium.cli.session_file import session_dir
from kohakuterrarium.cli.words import say
from kohakuterrarium.studio.usage.plans import plans_left
from kohakuterrarium.studio.usage.report import MOST_DAYS, days_of, report
from kohakuterrarium.studio.usage.spent import spent


async def _report(days: int) -> str:
    now = datetime.now().astimezone()
    found, plans = await asyncio.gather(
        asyncio.to_thread(spent, [session_dir()], now, days), plans_left()
    )
    return report(found, plans, now, days, say)


def usage_cli(args: argparse.Namespace) -> int:
    """Print the use of the last days, and what is left of subscriptions."""
    days = days_of(args.days)
    if days is None:
        text = "The number of days is from 1 to {most}, not {days}"
        print(say(text, most=MOST_DAYS, days=args.days), file=sys.stderr)
        return 2
    print(asyncio.run(_report(days)))
    return 0


__all__ = ["usage_cli"]
