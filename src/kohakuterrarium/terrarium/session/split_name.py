"""What a session split off another one is called: the old name and who is in it."""

from collections.abc import Container, Iterable, Mapping, Sequence
from typing import Any

from kohakuterrarium.session.store import SessionStore

# The old name and the one made of it, to tell the latter from a name the user gave.
SPLIT_NAME_KEY = "split_name"


def base_name(meta: Mapping[str, Any], creatures: Container[str]) -> str:
    """The name of a session without who is in it.

    Empty where it is only called like one of its ``creatures``.
    """
    name = str(meta.get("name") or "")
    base, made = meta.get(SPLIT_NAME_KEY) or ("", "")
    if name and name == made:
        return base
    if name in creatures:
        name = ""
    return name or str(meta.get("terrarium_name") or "")


def name_split_off(store: SessionStore, base: str, members: Sequence[str]) -> None:
    """Call the session of ``store`` ``base · first member +how many more``."""
    if not base or not members:
        return
    more = f" +{len(members) - 1}" if len(members) > 1 else ""
    name = f"{base} · {members[0]}{more}"
    store.meta["name"] = name
    store.meta[SPLIT_NAME_KEY] = [base, name]


def keep_name(store: SessionStore, meta: Mapping[str, Any]) -> None:
    """Give the part that goes on as the old session its name."""
    for key in ("name", SPLIT_NAME_KEY):
        if meta.get(key):
            store.meta[key] = meta[key]


def name_joined(store: SessionStore, others: Iterable[Mapping[str, Any]]) -> None:
    """Give a split-off session its old name back once it holds the old session again."""
    base, made = store.meta.get(SPLIT_NAME_KEY) or ("", "")
    if not base or store.meta.get("name") != made:
        return
    if any(
        not meta.get(SPLIT_NAME_KEY) and base_name(meta, ()) == base for meta in others
    ):
        store.meta["name"] = base
        store.meta[SPLIT_NAME_KEY] = None


__all__ = ["SPLIT_NAME_KEY", "base_name", "keep_name", "name_joined", "name_split_off"]
