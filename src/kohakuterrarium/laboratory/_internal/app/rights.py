"""What a worker may ask of the other nodes of a laboratory.

The host looks up every APP message of a worker here, those for itself and those
it would pass on to another worker. A message no row names is refused. What the
host asks of a worker is not limited.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID

# The two kinds of node a worker can ask.
HOST = "host"
WORKER = "worker"

# Stands for every type of a namespace.
ANY_TYPE = "*"


@dataclass(frozen=True)
class OpenRequest:
    """A request of the host that a worker has not answered yet."""

    request_id: str
    namespace: str
    type: str
    body: Any


@dataclass(frozen=True)
class Ask:
    """One message of a worker, with what the host is asking that worker now."""

    target: str
    namespace: str
    type: str
    body: Any
    open_requests: Sequence[OpenRequest] = ()


Rule = Callable[[Ask], bool]

# Messages between workers that a worker sends again when they may not have arrived.
# The receiver counts each once, so nobody has to wait for a silent worker.
SENT_AGAIN = frozenset(
    {("terrarium.broadcast", "inject"), ("terrarium.broadcast", "hears")}
)


def always(ask: Ask) -> bool:
    """Allow the message at any time."""
    return True


def told_to_subscribe(ask: Ask) -> bool:
    """Allow subscribing to exactly the channel the host is having it subscribe to."""
    if not isinstance(ask.body, dict):
        return False
    wanted = (ask.target, ask.body.get("graph_id"), ask.body.get("channel"))
    return any(
        (one.namespace, one.type) == ("terrarium.broadcast", "proxy_subscribe")
        and (one.body["peer"], one.body["graph_id"], one.body["channel"]) == wanted
        for one in ask.open_requests
    )


_CHANNELS: dict[str, Rule] = {
    "subscribe": told_to_subscribe,
    "unsubscribe": always,
    "hears_less": always,
    "hears": always,
    "heard_in": always,
    "listeners": always,
    "inject": always,
}

_TABLE: dict[str, dict[str, dict[str, Rule]]] = {
    HOST: {
        "studio.identity": dict.fromkeys(
            (
                "get_api_key",
                "note_key",
                "get_profile",
                "get_codex_token",
                "get_compact_model",
                "get_default_model",
                "get_pictures",
                "get_session_summary",
            ),
            always,
        ),
        "studio.fork": {"team": always},
        "studio.sessions": {"known": always},
        "terrarium.broadcast": _CHANNELS,
        "terrarium.group": dict.fromkeys(
            (
                "parts",
                "send",
                "act",
                "drives",
                "machines",
                "reserve",
                "release",
                "files",
                "spawn",
                "allow_more",
                "call_off",
                "is_awaited",
                "models",
                "money",
            ),
            always,
        ),
        "terrarium.output_wire": {"inject": always},
        "terrarium.session.sync": dict.fromkeys(
            (
                "meta",
                "event",
                "channel",
                "withdraw",
                "ends",
                "part_done",
                "artifacts",
                "artifact_piece",
                "artifact_end",
                "runs",
                "run_piece",
                "state",
                "state_piece",
                "drives",
                "drives_piece",
                "conversation",
                "conversation_piece",
            ),
            always,
        ),
        "terrarium.stream": {"frame": always},
        "terrarium.team": {"changed": always},
    },
    WORKER: {
        "terrarium.broadcast": _CHANNELS,
    },
}


class WorkerRights:
    """The table of one host; an application adds rows for its own namespaces."""

    def __init__(self) -> None:
        self._rows = {
            target: {name: dict(types) for name, types in rows.items()}
            for target, rows in _TABLE.items()
        }

    def allow(
        self, target: str, namespace: str, *types: str, rule: Rule = always
    ) -> None:
        """Let workers send ``types`` (all when none is named) to ``target`` nodes."""
        row = self._rows[target].setdefault(namespace, {})
        row.update(dict.fromkeys(types or (ANY_TYPE,), rule))

    def types_for(self, target: str) -> dict[str, frozenset[str]]:
        """What workers may send to ``target`` nodes: message types by namespace."""
        return {name: frozenset(row) for name, row in self._rows[target].items()}

    def permits(self, ask: Ask) -> bool:
        """Whether a worker may send this message."""
        rows = self._rows[HOST if ask.target == HOST_NODE_ID else WORKER]
        row = rows.get(ask.namespace, {})
        rule = row.get(ask.type) or row.get(ANY_TYPE)
        return rule is not None and rule(ask)


__all__ = [
    "ANY_TYPE",
    "HOST",
    "WORKER",
    "Ask",
    "OpenRequest",
    "Rule",
    "SENT_AGAIN",
    "WorkerRights",
    "always",
    "told_to_subscribe",
]
