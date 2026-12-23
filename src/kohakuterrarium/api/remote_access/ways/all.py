"""The ways KT offers, in the order the pages show them."""

from pathlib import Path

from kohakuterrarium.api.remote_access.ways.base import Way
from kohakuterrarium.api.remote_access.ways.cloudflare.fixed import CloudflareFixedWay
from kohakuterrarium.api.remote_access.ways.cloudflare.quick import CloudflareQuickWay
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from kohakuterrarium.api.remote_access.ways.ngrok import NgrokWay


def all_ways(folder: Path) -> tuple[Way, ...]:
    """Every way; what they keep lies in ``folder``."""
    quick = CloudflareQuickWay(folder)
    fixed = CloudflareFixedWay(folder, quick.download)
    return HomeWay(folder), quick, fixed, NgrokWay(folder)


__all__ = ["all_ways"]
