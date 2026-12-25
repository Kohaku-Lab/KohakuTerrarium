"""Who will read a message of a channel later, as the creatures' queues say it."""

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

Readers = dict[str, tuple[str, ...]]


def readers(shell: "KtuiShell", channel: str) -> Readers:
    """The names of those who read each message later, by its id."""
    found: dict[str, list[str]] = {}
    for entry in shell.entries.values():
        for item in entry.view.waiting_elsewhere():
            if item.get("later") and item.get("channel") == channel:
                names = found.setdefault(str(item.get("message_id") or ""), [])
                names.append(entry.view.name)
    return {one: tuple(sorted(names)) for one, names in found.items()}


def shown_under(rows: Iterable[dict[str, Any]], waiting: Readers) -> Readers:
    """The messages under which it is said: of those that follow each other and wait for
    the same creatures, the last."""
    ids = [str(row.get("message_id") or "") for row in rows]
    return {
        one: waiting[one]
        for one, after in zip(ids, [*ids[1:], ""])
        if one in waiting and waiting.get(after) != waiting[one]
    }


def later_line(names: Iterable[str]) -> str:
    return say("reads later: {names}", names=", ".join(names))


__all__ = ["Readers", "later_line", "readers", "shown_under"]
