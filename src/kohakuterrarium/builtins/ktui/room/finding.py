"""``/find`` in a channel: its decisions, and the messages with the words that are typed."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.format import one_line, said_at
from kohakuterrarium.builtins.ktui.palette.entry import Entry
from kohakuterrarium.builtins.ktui.room.lines import called, day_of
from kohakuterrarium.builtins.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

PAUSE_SECONDS = 0.15
TEXT_CELLS = 200


def _entry(row: dict[str, Any], decided: bool = False, words: str = "") -> Entry:
    text, at = str(row.get("text") or ""), said_at(row)
    when = f"{day_of(at.date())} {at:%H:%M}" if at is not None else ""
    return Entry(
        name=called(row),
        about=one_line(text, TEXT_CELLS),
        kind=when,
        action=str(row["message_id"]),
        icon="✓" if decided else " ",
        words=f"{text} {words}",
    )


class RoomSearch:
    """What the palette lists: ``rows``, or what was found for the words typed."""

    def __init__(self, shell: "KtuiShell", name: str):
        self.shell = shell
        self.name = name
        self.rows: list[Entry] = []
        # what was listed, by the id of the message
        self.messages: dict[str, dict[str, Any]] = {}
        self._found: list[Entry] = []
        self._query = ""
        self._task: asyncio.Task | None = None

    @property
    def entries(self) -> list[Entry]:
        return self._found if self._query else self.rows

    def typed(self, query: str) -> None:
        self.close()
        self._query, self._found = query.strip(), []
        if self._query:
            self._task = asyncio.create_task(self._look(query))
        else:
            self.shell.palette.relist(self.rows)

    async def _look(self, query: str) -> None:
        await asyncio.sleep(PAUSE_SECONDS)
        rooms = self.shell.chrome.rooms
        told = await rooms.find(self.name, self._query)
        self.messages |= {row["message_id"]: row for row in told["messages"]}
        # the palette keeps only rows with what was typed
        found = [_entry(row, words=query) for row in told["messages"]]
        if told["more"]:
            more = say("these are the newest; more words find older ones")
            found.append(Entry(name=more, tone="muted", words=query))
        self._found = found
        self.shell.palette.relist(found)

    def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None


async def find_in_channel(shell: "KtuiShell") -> None:
    """Lists the channel's messages and goes to the one that is chosen."""
    channel = shell.chrome.channel
    if not shell.chrome.rooms.is_kept(channel.name):
        return
    decisions = await shell.chrome.rooms.decisions(channel.name)
    rows = [_entry(row, decided=True) for row in decisions]
    search = RoomSearch(shell, channel.name)
    search.messages = {row["message_id"]: row for row in decisions}
    nothing = Entry(name=say("no decisions yet · type to find messages"), tone="muted")
    picked = await shell.palette.pick(
        say("find in #{name}", name=channel.name),
        "…",
        lambda: rows or [nothing],
        search,
    )
    if picked and shell.chrome.channel is channel:
        await channel.jump(search.messages[picked])


__all__ = ["RoomSearch", "find_in_channel"]
