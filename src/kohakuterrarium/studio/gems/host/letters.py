"""How a creature anywhere in KT writes to a Gem."""

from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from kohakuterrarium.studio.manage.targets import members, running, session_name
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.terrarium.tools.hooks import register_outside

if TYPE_CHECKING:
    from kohakuterrarium.studio.gems.host.host import GemHost

LETTER_CHARS = 20000
_hosts: "WeakKeyDictionary[Any, GemHost]" = WeakKeyDictionary()


def register(engine: Any, host: "GemHost") -> None:
    """The Gems of ``host`` can be written to by the creatures of ``engine``."""
    _hosts[engine] = host
    register_outside(names, deliver)


def unregister(engine: Any) -> None:
    _hosts.pop(engine, None)


def names(engine: Any) -> list[str]:
    """Who can be written to from any graph of ``engine``."""
    host = _hosts.get(engine)
    return [gem.name for gem in host.living()] if host is not None else []


def deliver(engine: Any, sender: Any, name: str, message: Any) -> bool:
    """Hand a message to the Gem ``name``, which wakes it; whether there is one.

    A name that somebody in the group of ``sender`` has is never meant for a Gem.
    """
    host = _hosts.get(engine)
    if host is None or any(
        name in creature_name_aliases(creature)
        for creature in members(host.service, sender.graph_id)
    ):
        return False
    for gem in host.living():
        if gem.name.casefold() != name.casefold():
            continue
        store = engine._session_stores.get(sender.graph_id)
        gem.hear(
            {
                "kind": "message",
                "wake": True,
                "session": session_name(host.service, sender.graph_id),
                "title": running(host.service).get(sender.graph_id, ""),
                "path": str(store.path) if store is not None else "",
                "creature": sender.name,
                "text": str(message)[:LETTER_CHARS],
            }
        )
        return True
    return False


__all__ = ["deliver", "names", "register", "unregister"]
