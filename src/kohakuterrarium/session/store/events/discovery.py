"""Discover agent namespaces from a session's event keys.

Event keys look like ``<namespace>:e<sequence>``. Attached agents use the
namespace ``<host>:attached:<role>:<attach sequence>``. The role of an agent that a
plugin runs beside its creature is ``beside:<plugin>/<its role>``.
"""

from collections.abc import Iterable
from typing import Any

_FRAMEWORK_NAMESPACES = {"terrarium"}
_ATTACHED = ":attached:"
_BESIDE = "beside:"
# In every key of an agent beside a creature.
IN_BESIDE = f"{_ATTACHED}{_BESIDE}"


def _namespaces(event_keys: Iterable[str]) -> Iterable[str]:
    for key in event_keys:
        parts = key.rsplit(":e", 1)
        if len(parts) == 2:
            yield parts[0]


def is_agent(namespace: str) -> bool:
    """Whether ``namespace`` is a standalone agent's own."""
    return _ATTACHED not in namespace and namespace not in _FRAMEWORK_NAMESPACES


def beside_role(plugin: str, role: str) -> str:
    """The role under which an agent of ``plugin`` is attached beside its creature."""
    return f"{_BESIDE}{plugin}/{role}"


def is_beside(namespace: str) -> bool:
    """Whether an agent that a plugin runs beside a creature recorded ``namespace``.

    What it used is in the log of the creature, under the name of the plugin.
    """
    return IN_BESIDE in namespace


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
    """Return the attached agents among ``namespaces``, those of one role by number.

    One beside a creature names its ``plugin``, and as ``role`` what it is there.
    """
    found = []
    for namespace in namespaces:
        host, marker, remainder = namespace.partition(_ATTACHED)
        if not marker:
            continue
        # Roles may contain colons, so split the sequence from the right.
        role, _, sequence = remainder.rpartition(":")
        if not role or not sequence.lstrip("-").isdigit():
            continue
        entry = {
            "host": host,
            "role": role,
            "attach_seq": int(sequence),
            "namespace": namespace,
        }
        if role.startswith(_BESIDE):
            plugin, _, role = role.removeprefix(_BESIDE).rpartition("/")
            entry |= {"plugin": plugin, "role": role}
        found.append(entry)
    # Keys sort 10 before 2.
    places = {}
    for entry in found:
        place = (entry["host"], entry.get("plugin", ""), entry["role"])
        places.setdefault(place, []).append(entry)
    return [
        one
        for entries in places.values()
        for one in sorted(entries, key=lambda entry: entry["attach_seq"])
    ]
