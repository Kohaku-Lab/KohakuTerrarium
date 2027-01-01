"""The part of the caller's group that runs on other machines, asked of the host."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.graph.part import graph_part
from kohakuterrarium.terrarium.tools.context import GroupContext, machine_links

if TYPE_CHECKING:
    from kohakuterrarium.llm.presets.usable import UsableModel

HOST_MACHINE = "_host"
HOST_SILENT = "The host cannot be asked now, so no creature was started."
COMING_NOTE = (
    "The team is just coming back. The message waits and is delivered with it; you are "
    "told if the receiver is gone by then."
)
HELD_NOTE = (
    "The machine is away or cannot be reached. The message waits until it is back; "
    "you are told if the receiver is gone by then."
)


@dataclass(frozen=True)
class SentDirect:
    """How a ``group_send`` message to another machine fared.

    ``held_for`` names the machine it waits for. With ``team_comes`` it waits until the
    team, which is just being resumed, is whole. ``refusal`` says why it did not go.
    """

    to: str
    message_id: str = ""
    held_for: str = ""
    refusal: str = ""
    team_comes: bool = False

    def to_dict(self) -> dict[str, Any]:
        waits = bool(self.held_for) or self.team_comes
        fared: dict[str, Any] = {"delivered": not waits, "to": self.to}
        if self.team_comes:
            fared |= {"team_comes_back": True, "note": COMING_NOTE}
        if self.held_for:
            fared |= {"held_for": self.held_for, "note": HELD_NOTE}
        return {**fared, "message_id": self.message_id}


@dataclass(frozen=True)
class DrivesElsewhere:
    """What the other machines of a group answered to a Drive tool.

    ``cards`` are for the caller's chat; ``missing`` says why a machine is left out.
    """

    results: list[ToolResult]
    cards: list[dict[str, Any]]
    missing: list[str]


class GroupLink(Protocol):
    """This machine's way to ask the host for a group; ``engine._group_link``."""

    @property
    def machine(self) -> str:
        """What this machine is called."""

    @property
    def reaches_managers(self) -> bool:
        """Whether the host may know a manager that this machine does not."""

    async def parts(self, creature_id: str) -> list[dict[str, Any]] | None:
        """The parts of a creature's graph on other machines; None without an answer."""

    async def money(self, creature_id: str, to: str, word: str, value: Any) -> bool:
        """Bring a word on the money of a team; False when it has to be sent again."""

    async def send(self, caller: Any, to: str, message: Any) -> SentDirect:
        """Send ``message`` of ``caller`` to a creature on another machine."""

    def waiting_of(self, creature_id: str) -> list[str]:
        """Where the messages of a creature wait to go, one entry for each."""

    async def act(
        self, caller: Any, tool: str, args: dict[str, Any]
    ) -> ToolResult | None:
        """Have the host run a group tool; None when it cannot be asked."""

    async def drives(
        self, caller: Any, tool: str, args: dict[str, Any]
    ) -> DrivesElsewhere | None:
        """Use a Drive tool on the other machines; None when the host cannot be asked."""

    async def machines(self, caller: Any) -> list[str]:
        """The connected machines ``caller`` may start creatures on."""

    async def models(self, caller: Any) -> "dict[str, list[UsableModel] | str]":
        """What ``caller`` may name for a child on each other machine, or why that is not
        known; the host stands for all of them when it cannot be asked."""

    async def reserve(
        self, caller: Any, name: str, channels: list[str]
    ) -> dict[str, Any] | None:
        """Hold a place for a child that starts here: ``ticket``, ``team_size`` and
        ``group_size``.

        ``refused`` says why there is none; None when the host cannot be asked.
        """

    async def release(self, ticket: str) -> None:
        """Give a place back once the child runs or was not started."""

    async def send_folder(
        self, caller: Any, to: str, folder: str, files: dict[str, Any]
    ) -> str:
        """Bring the config folder of a child to the machine ``to``; why not, or empty."""

    async def spawn(
        self, caller: Any, to: str, order: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Start a child on the machine ``to``; None when the host cannot be asked."""


@dataclass(frozen=True)
class WholeGroup:
    """Every known part of a group, the own one first.

    ``unseen`` holds the machines nothing is known of, with the channels to them.
    """

    parts: list[dict[str, Any]]
    unseen: dict[str, list[str]]


def host_link(gctx: GroupContext) -> GroupLink | None:
    """The way to the host, for any group of a machine that is connected to one."""
    return getattr(gctx.engine, "_group_link", None)


def link_of(gctx: GroupContext) -> GroupLink | None:
    """The way to the host, for a group that has a part on another machine."""
    if not machine_links(gctx.engine, gctx.graph.graph_id):
        return None
    return host_link(gctx)


async def whole_group(gctx: GroupContext) -> WholeGroup:
    """The caller's group with what runs on other machines."""
    own = graph_part(gctx.engine, gctx.graph)
    unseen = machine_links(gctx.engine, gctx.graph.graph_id)
    link = link_of(gctx)
    others = await link.parts(gctx.caller.creature_id) if link is not None else None
    if others is None:
        return WholeGroup([own], unseen)
    seen = {HOST_MACHINE, *(part["machine"] for part in others)}
    return WholeGroup(
        [{**own, "machine": link.machine}, *(_marked(part) for part in others)],
        {machine: on for machine, on in unseen.items() if machine not in seen},
    )


def _marked(part: dict[str, Any]) -> dict[str, Any]:
    """The part with its machine at each creature, and no status that may be old."""
    here = {"machine": part["machine"]}
    if "away_since" in part:
        here["status"] = "away"
    elif part.get("silent"):
        here["status"] = "no answer"
    marked = [one | here for one in part["creatures"]]
    # One that was stopped meanwhile counts as stopped, whatever its machine does.
    for one, before in zip(marked, part["creatures"]):
        if before["status"] == "stopped":
            one["status"] = "stopped"
    return {**part, "creatures": marked}


def later_text(waiting: Iterable[dict[str, str]], done: str = "removed") -> str:
    """One sentence on what is ``done`` later, empty when nothing waits."""
    places: dict[str, list[str]] = {}
    for one in waiting:
        places.setdefault(one["machine"], []).append(one["name"])
    said = [
        f"{', '.join(names)} on {machine!r}, as soon as that machine is back"
        for machine, names in places.items()
    ]
    return f"Still to be {done}: {'; '.join(said)}." if said else ""


__all__ = [
    "DrivesElsewhere",
    "GroupLink",
    "HOST_SILENT",
    "SentDirect",
    "WholeGroup",
    "host_link",
    "later_text",
    "link_of",
    "whole_group",
]
