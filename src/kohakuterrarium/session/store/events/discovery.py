"""Discover agent namespaces from a session's event keys.

Event keys look like ``<namespace>:e<sequence>``. Attached agents use the
namespace ``<host>:attached:<role>:<attach sequence>``.
"""

from collections.abc import Iterable
from typing import Any

_FRAMEWORK_NAMESPACES = {"terrarium"}
_ATTACHED = ":attached:"


def _namespaces(event_keys: Iterable[str]) -> Iterable[str]:
    for key in event_keys:
        parts = key.rsplit(":e", 1)
        if len(parts) == 2:
            yield parts[0]


def is_agent(namespace: str) -> bool:
    """Whether ``namespace`` is a standalone agent's own."""
    return _ATTACHED not in namespace and namespace not in _FRAMEWORK_NAMESPACES


def discover_namespaces(event_keys: Iterable[str]) -> list[str]:
    """Return every event namespace, attached and framework ones included."""
    return list(dict.fromkeys(_namespaces(event_keys)))


def discover_agents(namespaces: Iterable[str]) -> list[str]:
    """Return the standalone agent names among ``namespaces``, in their order.

    Framework and attached-agent namespaces are excluded so resume does not
    rebuild them as standalone creatures.
    """
    return list(filter(is_agent, namespaces))


def discover_attached_agents(namespaces: Iterable[str]) -> list[dict[str, Any]]:
    """Return the attached agents among ``namespaces``, in their order."""
    found = []
    for namespace in namespaces:
        host, marker, remainder = namespace.partition(_ATTACHED)
        if not marker:
            continue
        # Roles may contain colons, so split the sequence from the right.
        role, _, sequence = remainder.rpartition(":")
        if not role or not sequence.lstrip("-").isdigit():
            continue
        found.append(
            {
                "host": host,
                "role": role,
                "attach_seq": int(sequence),
                "namespace": namespace,
            }
        )
    return found
