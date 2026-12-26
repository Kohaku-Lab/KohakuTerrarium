"""What there is to tell now, in short, for a place that shows it all the time."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.api.push.items import (
    WAITS,
    WORKS,
    Item,
    outside_items,
    read_items,
    told_items,
)
from kohakuterrarium.api.push.notices import place_of
from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    refreshed_open_list,
    saved_open_rows,
)
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.utils.wording.plain import plain_text

if TYPE_CHECKING:
    from kohakuterrarium.api.push.push import Push

# How old the list may be, and how many of each kind are told.
WITHIN_SECONDS = 2.0
MOST = 5


def _row(item: Item) -> dict[str, Any]:
    return {
        "id": item.id,
        "who": item.called or item.who,
        "session": item.session,
        "tool": item.tool,
        "text": plain_text(item.text),
        "at": item.at or item.since,
        "place": place_of(item),
    }


async def at_a_glance(push: "Push", user: int | None) -> dict[str, Any]:
    """``waits`` what waits for the user, ``works`` which turns go on, ``told`` what the
    Gems found and nobody opened: the newest of each, and ``count`` of all that waits.

    A node that sleeps is not woken.
    """
    service = push.service_of(user)
    items: dict[str, Item] = {}
    if service is not None:
        folders, directory = push.folders_of(user), directory_of(service)
        if directory is not None and directory.asleep:
            rows = await saved_open_rows(service, folders, user)
        else:
            within = WITHIN_SECONDS
            listed = await refreshed_open_list(service, folders, user, within=within)
            rows = listed.since("")["rows"]
            items |= outside_items(
                await push.managers_of(user, "symbiont_keeper") or []
            )
            gems = await push.managers_of(user, "gem_keeper") or []
            items |= told_items(gems, {})[0]
        items |= read_items(rows, {}).items
    newest = sorted(items.values(), key=lambda item: item.at or item.since)[::-1]
    waits = [item for item in newest if item.kind == WAITS]
    works = [item for item in newest if item.kind == WORKS]
    told = [item for item in newest if item.kind == "told"]
    short = {"waits": waits, "works": works, "told": told}
    return {
        "count": len(waits),
        **{kind: [_row(item) for item in some[:MOST]] for kind, some in short.items()},
    }


__all__ = ["at_a_glance"]
