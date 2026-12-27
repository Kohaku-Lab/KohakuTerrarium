"""Serializable DTOs shared by the terrarium service implementations.

Defines the identity/topology :class:`CreatureInfo` snapshot and the small
serialization helpers Local, Remote, and MultiNode services share at their
boundary. The live
:class:`~kohakuterrarium.terrarium.creature.host.Creature` is not serializable
(it holds the Agent, channels, …), so the service Protocol returns these DTOs.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol, TypedDict

from kohakuterrarium.core.token_ledger import token_snapshot
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.llm.profiles.access import (
    creature_capabilities,
    normalize_capabilities,
)
from kohakuterrarium.terrarium.budding.descent import bud_of
from kohakuterrarium.terrarium.creature.screens import screens_of
from kohakuterrarium.terrarium.spawn.budget import Place


class _BranchExecutionResult(TypedDict, total=False):
    execution_error: str


class BranchMutationResult(_BranchExecutionResult):
    """Completed branch mutation returned across service boundaries."""

    status: Literal["completed"]
    request_id: str
    turn_index: int
    branch_id: int
    parent_branch_path: list[list[int]]


def _branch_coordinates(agent: Any, request_id: str | None) -> tuple[int, int, Any]:
    """Return where the request's rerun ran, else where the agent is now.

    The agent may already be on a later turn when the rerun's caller wakes."""
    rerun = getattr(agent, "_rerun_branch", None)
    if rerun is not None and rerun.request_id == request_id:
        return rerun.turn_index, rerun.branch_id, rerun.parent_branch_path
    return (
        int(getattr(agent, "_turn_index", 0)),
        int(getattr(agent, "_branch_id", 0)),
        getattr(agent, "_parent_branch_path", ()) or (),
    )


def completed_branch_result(agent: Any, request_id: str | None) -> BranchMutationResult:
    """Serialize an accepted branch mutation and its request-scoped execution error."""
    turn_index, branch_id, parent_path = _branch_coordinates(agent, request_id)
    failure = getattr(agent, "_branch_execution_error", None)
    return {
        "status": "completed",
        **(
            {"execution_error": failure[1]}
            if request_id and failure and failure[0] == request_id
            else {}
        ),
        "request_id": request_id or uuid.uuid4().hex,
        "turn_index": turn_index,
        "branch_id": branch_id,
        "parent_branch_path": [list(pair) for pair in parent_path],
    }


class RewindResult(TypedDict):
    """Completed conversation rewind returned across service boundaries."""

    status: Literal["rewound"]
    position: int
    request_id: str


class CreatureLike(Protocol):
    """Structural subset required to build a serializable creature snapshot."""

    creature_id: str
    name: str
    graph_id: str
    is_running: bool
    is_privileged: bool
    parent_creature_id: str | None
    listen_channels: list[str]
    send_channels: list[str]
    agent: Any


@dataclass(frozen=True)
class SentToChannel:
    """A channel message, and the other machines that do not have it yet.

    It waits for those in ``held_for``; those in ``not_delivered_to`` will not get it.
    """

    message_id: str
    held_for: tuple[str, ...] = ()
    not_delivered_to: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, body: dict[str, Any]) -> "SentToChannel":
        """The message as a worker describes it; an older one gives the id alone."""
        return cls(
            str(body.get("message_id", "")),
            tuple(body.get("held_for") or ()),
            tuple(body.get("not_delivered_to") or ()),
        )

    def to_dict(self) -> dict[str, Any]:
        """The message id, and the machines when there are any."""
        found: dict[str, Any] = {"message_id": self.message_id}
        if self.held_for:
            found["held_for"] = list(self.held_for)
        if self.not_delivered_to:
            found["not_delivered_to"] = list(self.not_delivered_to)
        return found


@dataclass(frozen=True)
class CreatureInfo:
    """Identity + topology snapshot of a single creature.

    Serializable; safe to send over Lab. The live
    :class:`~kohakuterrarium.terrarium.creature.host.Creature` object
    is *not* serializable (holds Agent, channels, etc.), so the
    Protocol returns this DTO instead.
    """

    creature_id: str
    name: str
    graph_id: str
    is_running: bool
    is_privileged: bool
    parent_creature_id: str | None
    listen_channels: tuple[str, ...]
    send_channels: tuple[str, ...]
    # Empty values preserve deferred model resolution.
    model: str = ""
    llm_name: str = ""
    config_name: str = ""
    # Earlier names that still address the creature.
    former_names: tuple[str, ...] = ()
    # Ids of earlier runs, which address the creature only within its session.
    former_ids: tuple[str, ...] = ()
    # The id of its picture.
    look: str = field(default="", compare=False)
    # Running usage counters are telemetry, not identity: excluded from eq/hash.
    token_usage: dict[str, int] = field(default_factory=dict, compare=False)
    context_tokens: int = field(default=0, compare=False)
    turn: dict[str, Any] | None = field(default=None, compare=False)
    # ``history_edit`` False means the creature cannot mutate its conversation
    # history (external harness without the ``history_edit`` interface). Cached
    # telemetry, not identity: excluded from eq/hash.
    capabilities: dict[str, bool] = field(
        default_factory=lambda: normalize_capabilities(None), compare=False
    )
    # Contact with the outside agent when the creature is a guest's seat.
    guest: dict[str, Any] | None = field(default=None, compare=False)
    # ``creature_id`` (empty when it is gone) and ``name`` of what it is a bud of.
    bud_of: dict[str, str] | None = field(default=None, compare=False)
    # The folder it works in, on its own machine.
    pwd: str = field(default="", compare=False)
    # Another place its tools work at, and how the line there is.
    works_at: dict[str, Any] | None = field(default=None, compare=False)
    # Its place in the line of creators; see ``spawn.budget.Place``.
    place: dict[str, Any] | None = field(default=None, compare=False)
    # The places it works at with mouse and keyboard, and its browser.
    screens: tuple[str, ...] = field(default=(), compare=False)
    # Its Drives that stopped and need the user.
    stopped_drives: tuple[dict[str, Any], ...] = field(default=(), compare=False)
    # In the answer to a start: it has the defaults that came with the request.
    prepared: bool = field(default=False, compare=False)


def recorded_channel_message(channel: str, row: dict[str, Any]) -> dict[str, Any]:
    """A recorded message in the shape of :func:`_channel_message_to_dict`."""
    ts = float(row.get("ts") or 0.0)
    return {
        "message_id": "",
        "sender_id": None,
        "reply_to": None,
        "quote": None,
        **row,
        "channel": channel,
        "timestamp": datetime.fromtimestamp(ts).isoformat() if ts else "",
    }


def _channel_message_to_dict(m: Any) -> dict[str, Any]:
    """Serialize a :class:`ChannelMessage` to a JSON-friendly dict.

    Used by ``channel_history`` so the API surface returns the same
    shape on both local and remote service paths.  ``timestamp`` is
    ISO-8601 and ``ts`` the same in seconds; ``content``
    is passed through verbatim (string or list-of-parts).
    """
    return {
        **m.fields(),
        "channel": m.channel,
        "timestamp": m.timestamp.isoformat(),
        "ts": m.timestamp.timestamp(),
    }


def _folder(agent: Any) -> str:
    executor = getattr(agent, "executor", None)
    return str(getattr(executor, "_working_dir", None) or "")


def _place_of(agent: Any) -> Any:
    return getattr(agent, "place_facts", None)


def creature_to_info(creature: CreatureLike) -> CreatureInfo:
    """Build a :class:`CreatureInfo` snapshot from a live Creature."""
    agent = getattr(creature, "agent", None)
    llm = getattr(agent, "llm", None) if agent is not None else None
    model = (
        getattr(llm, "model", "")
        or getattr(getattr(llm, "config", None), "model", "")
        or (getattr(agent, "config", None) and getattr(agent.config, "model", ""))
        or ""
    )
    # Fall back to the raw model when no canonical provider/name is available.
    llm_name = ""
    get_ident = getattr(agent, "llm_identifier", None) if agent is not None else None
    if callable(get_ident):
        try:
            llm_name = get_ident() or ""
        except Exception:
            pass
    llm_name = llm_name or str(model or "")
    config = getattr(creature, "config", None) or getattr(agent, "config", None)
    config_name = getattr(config, "name", "") if config is not None else ""
    tokens = token_snapshot(agent)
    turn_status = getattr(creature, "turn_status", None)
    return CreatureInfo(
        turn=turn_status() if callable(turn_status) else None,
        creature_id=creature.creature_id,
        name=creature.name,
        graph_id=creature.graph_id,
        is_running=creature.is_running,
        is_privileged=creature.is_privileged,
        parent_creature_id=creature.parent_creature_id,
        listen_channels=tuple(creature.listen_channels),
        send_channels=tuple(creature.send_channels),
        model=str(model or ""),
        llm_name=str(llm_name or ""),
        config_name=str(config_name or ""),
        former_names=tuple(getattr(creature, "former_names", None) or ()),
        former_ids=tuple(getattr(creature, "former_ids", None) or ()),
        look=str(getattr(creature, "look", "") or ""),
        token_usage=tokens["token_usage"],
        context_tokens=tokens["context_tokens"],
        capabilities=creature_capabilities(agent),
        guest=agent.presence() if is_guest(agent) else None,
        bud_of=bud_of(creature),
        pwd=_folder(agent),
        works_at=place_facts() if (place_facts := _place_of(agent)) else None,
        place=Place.of(creature).to_dict() if hasattr(creature, "spawn") else None,
        screens=tuple(screens_of(agent)),
        stopped_drives=tuple(getattr(creature, "stopped_drives", None) or ()),
    )


__all__ = [
    "BranchMutationResult",
    "CreatureInfo",
    "RewindResult",
    "creature_to_info",
]
