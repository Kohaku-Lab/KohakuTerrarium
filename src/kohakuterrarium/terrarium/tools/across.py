"""The part of the caller's group that runs on other machines, asked of the host."""

from dataclasses import dataclass
from typing import Any, Protocol

from kohakuterrarium.terrarium.graph.part import graph_part
from kohakuterrarium.terrarium.tools.context import GroupContext, machine_links

HOST_MACHINE = "_host"
HELD_NOTE = (
    "The machine is away or cannot be reached. The message is delivered when it is "
    "back; you are told if it is given up."
)


@dataclass(frozen=True)
class SentDirect:
    """How a ``group_send`` message to another machine fared.

    ``held_for`` names the machine it waits for; ``refusal`` says why it did not go.
    """

    to: str
    message_id: str = ""
    held_for: str = ""
    refusal: str = ""

    def to_dict(self) -> dict[str, Any]:
        fared: dict[str, Any] = {"delivered": not self.held_for, "to": self.to}
        if self.held_for:
            fared |= {"held_for": self.held_for, "note": HELD_NOTE}
        return {**fared, "message_id": self.message_id}


class GroupLink(Protocol):
    """This machine's way to ask the host for a group; ``engine._group_link``."""

    @property
    def machine(self) -> str:
        """What this machine is called."""

    async def parts(self, creature_id: str) -> list[dict[str, Any]] | None:
        """The parts of a creature's graph on other machines; None without an answer."""

    async def send(self, caller: Any, to: str, message: Any) -> SentDirect:
        """Send ``message`` of ``caller`` to a creature on another machine."""


@dataclass(frozen=True)
class WholeGroup:
    """Every known part of a group, the own one first.

    ``unseen`` holds the machines nothing is known of, with the channels to them.
    """

    parts: list[dict[str, Any]]
    unseen: dict[str, list[str]]


def link_of(gctx: GroupContext) -> GroupLink | None:
    """The way to the host, for a group that has a part on another machine."""
    if not machine_links(gctx.engine, gctx.graph.graph_id):
        return None
    return getattr(gctx.engine, "_group_link", None)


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
    return {**part, "creatures": [one | here for one in part["creatures"]]}


__all__ = [
    "GroupLink",
    "SentDirect",
    "WholeGroup",
    "link_of",
    "whole_group",
]
