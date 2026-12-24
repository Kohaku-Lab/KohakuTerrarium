"""Pure creature-id helpers (mint / clean / decode).

This stdlib-only leaf lets :mod:`terrarium.creature_host` mint ids and
:mod:`terrarium.drive.runtime` decode persisted ids for resume remapping without
coupling either module to the other's heavier import graph.
"""

import re
from collections.abc import Container, Iterable
from uuid import uuid4

# A ``_safe_creature_id`` suffix: an underscore + 8 lowercase hex chars.
_ID_SUFFIX_RE = re.compile(r"_[0-9a-f]{8}$")


def next_free(name: str, taken: Container[str]) -> str:
    """``name``, or the first free one of ``name_2``, ``name_3``, ..."""
    candidate, number = name, 2
    while candidate in taken:
        candidate, number = f"{name}_{number}", number + 1
    return candidate


def is_minted_key(key: str, creature_id: str, former_ids: Iterable[str] = ()) -> bool:
    """Whether ``key`` is ``creature_id``, a former id, or ``<id>_<n>``."""
    return any(
        key == own or bool(re.fullmatch(re.escape(own) + r"_\d+", key))
        for own in (creature_id, *former_ids)
    )


def name_with_machine(name: str, node: str) -> str:
    """``name`` followed by the machine ``node``: ``ann_worker-1``."""
    return f"{name}_{_clean_creature_name(node).strip('_')}"


def _clean_creature_name(name: str) -> str:
    """The id-safe form of a config name (alnum / ``-`` / ``_`` preserved)."""
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)


def _safe_creature_id(name: str) -> str:
    """Mint a unique creature id from a config name.

    Names from a recipe are usually meaningful and unique within the recipe, but
    the engine namespace is process-wide — append a short random suffix so two
    recipes with the same creature name don't collide.
    """
    cleaned = _clean_creature_name(name)
    return f"{cleaned or 'creature'}_{uuid4().hex[:8]}"


def _decode_creature_name(creature_id: str) -> str:
    """Recover the cleaned config name a :func:`_safe_creature_id` encoded.

    Strips exactly one trailing ``_<8 hex>`` suffix; an id minted some other way
    (an explicit ``creature_id=``) is returned unchanged. Used by resume to match
    a persisted (old-runtime-id) assignee to a resumed creature by stable name.
    """
    return _ID_SUFFIX_RE.sub("", creature_id)
