"""Reading the providers' own model lists side by side, each given out as it arrives."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.builtins.ktui.models.sources import ModelSource
from kohakuterrarium.builtins.ktui.words import reason_of, say

NO_LIST = "this provider lists no models"


@dataclass(frozen=True)
class ProviderList:
    """What a provider lists. ``rows`` is None until it is read; ``why`` says why there are
    none; ``left`` counts the providers still being read."""

    name: str
    rows: list[dict[str, Any]] | None = None
    why: str = ""
    left: int = 0


def reason(exc: BaseException) -> str:
    detail = str(getattr(exc, "detail", "") or "")
    return say(detail) if detail else say(reason_of(exc))


async def read_lists(
    source: ModelSource, names: list[str], again: str = ""
) -> AsyncIterator[ProviderList]:
    """The list of every provider in ``names``; ``again`` is asked for a new one. A list that
    was old comes a second time once it is renewed."""
    reads = {
        asyncio.ensure_future(_read(source, name, refresh=name == again)): name
        for name in names
    }
    waiting, old, left = set(reads), [], len(names)
    try:
        while waiting:
            done, waiting = await asyncio.wait(
                waiting, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                got, stale = task.result()
                left -= 1
                if stale:
                    old.append(got.name)
                yield replace(got, left=left)
        for name in old:
            got, _ = await _read(source, name, revalidate=True)
            if got.rows:
                yield got
    finally:
        for task in reads:
            task.cancel()


async def _read(
    source: ModelSource, name: str, **how: bool
) -> tuple[ProviderList, bool]:
    try:
        body = await source.offered(name, **how) or {}
    except Exception as exc:
        return ProviderList(name, [], reason(exc)), False
    rows = [row for row in body.get("models") or [] if row.get("id")]
    return ProviderList(name, rows, "" if rows else say(NO_LIST)), bool(
        body.get("stale")
    )
