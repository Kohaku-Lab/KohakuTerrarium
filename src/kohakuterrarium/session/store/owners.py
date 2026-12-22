"""Who started a session, as opaque names a higher layer gives."""

from collections.abc import Iterable, Mapping
from typing import Any

OWNERS_KEY = "owners"


def owners_of(meta: Mapping[str, Any]) -> list[str]:
    """The owners in session metadata; empty when none was recorded."""
    owners = meta.get(OWNERS_KEY)
    return [str(owner) for owner in owners] if isinstance(owners, (list, tuple)) else []


def add_owners(store: Any, owners: Iterable[str]) -> list[str]:
    """Add ``owners`` to the session of ``store`` and return all it has then."""
    held = owners_of(store.meta)
    merged = sorted({*held, *owners})
    if merged != held:
        store.meta[OWNERS_KEY] = merged
    return merged


__all__ = ["OWNERS_KEY", "add_owners", "owners_of"]
