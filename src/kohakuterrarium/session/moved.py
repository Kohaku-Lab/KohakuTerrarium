"""The metadata of a saved session, with its paths where they are now."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.session.machines.holder import NODE_KEY, is_of_worker
from kohakuterrarium.utils.moved import follow, has_moved


def followed_meta(meta: dict[str, Any]) -> dict[str, Any]:
    """``meta`` with every path in it as it is after KT was moved (blocking).

    A session that a worker has names folders of that machine and stays as it is.
    """
    return meta if is_of_worker(meta) else follow(meta)


def keys_to_follow(keys: tuple[str, ...] | None) -> tuple[str, ...] | None:
    """What to read for ``keys`` so that :func:`followed_meta` can judge it."""
    if keys is None or NODE_KEY in keys or not has_moved():
        return keys
    return (*keys, NODE_KEY)


def only(meta: Mapping[str, Any], keys: tuple[str, ...] | None) -> dict[str, Any]:
    """The part of ``meta`` that ``keys`` name; all of it for None."""
    return {key: value for key, value in meta.items() if keys is None or key in keys}


__all__ = ["followed_meta", "keys_to_follow", "only"]
