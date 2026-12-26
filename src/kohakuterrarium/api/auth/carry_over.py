"""Projects, preferences and Studio go along when accounts are turned on or off.

Where every caller needs an account, the first administrator goes on with what the
server had without them; without accounts the server goes on with what they left.
Sessions stay in their folder, see :mod:`kohakuterrarium.api.auth.accounts.first_admin`.
"""

import threading
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.api.auth.accounts.first_admin import first_admin
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.namespace import shared_session_dir, user_session_dir
from kohakuterrarium.studio.identity.ui_prefs import (
    DEFAULTS,
    load_prefs,
    merge_devices,
    save_prefs,
)
from kohakuterrarium.studio.persistence.projects.marks import MARKS_KEY
from kohakuterrarium.studio.persistence.projects.store import (
    load_document,
    update_document,
)
from kohakuterrarium.studio.raising.record import Records
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")
_LOCK = threading.Lock()


def carry_over(config: AuthConfig) -> None:
    """Bring them to where they are used now, once for each change (requires blocking).

    What was deleted at the place they come from is deleted at the other one too. A
    failure is logged, and the next start tries again.
    """
    with _LOCK:
        try:
            _carry_over(config)
        except Exception:
            logger.exception("projects and preferences did not go along")


def _carry_over(config: AuthConfig) -> None:
    known = _known()
    if config.multi_user == "required":
        admin = first_admin()
        if admin is None:
            return
        target = admin.id
    elif config.multi_user_enabled:
        return
    else:
        target = None
    used = known.get("user")
    if used == target:
        return
    # From one administrator to another only what was there without accounts goes.
    source = used if target is None else None
    newer = "user" in known and source == used
    before = {
        kind: ids if newer else () for kind, ids in (known.get("ids") or {}).items()
    }
    ids = {
        "prefs": _prefs(source, target, before.get("prefs", ()), newer),
        **_projects(source, target, before, newer),
        "creatures": _creatures(source, target, before.get("creatures", ()), newer),
    }
    _file().parent.mkdir(parents=True, exist_ok=True)
    write_json(_file(), {"user": target, "ids": ids})
    logger.info("projects and preferences went along", source=source, target=target)


def carried_to(user_id: int) -> dict[str, list[str]]:
    """The ids of what the account got from the shared place, by their kind."""
    known = _known()
    return known.get("ids") or {} if known.get("user") == user_id else {}


def joined(
    ours: Mapping[str, T],
    theirs: Mapping[str, T],
    gone: Collection[str] = (),
    *,
    newer: bool,
) -> dict[str, T]:
    """Both by id; ``newer``: theirs count where both have one, and come first.

    Of ours those in ``gone`` go that the others have no more.
    """
    left = {key: one for key, one in ours.items() if key in theirs or key not in gone}
    first, second = (theirs, left) if newer else (left, theirs)
    return {**first, **{key: second[key] for key in second if key not in first}}


def _projects(
    source: int | None,
    target: int | None,
    before: Mapping[str, Collection[str]],
    newer: bool,
) -> dict[str, list[str]]:
    theirs = load_document(source)

    def join(document: dict[str, Any]) -> dict[str, list[str]]:
        ours, others = (
            {one["id"]: one for one in d["projects"]} for d in (document, theirs)
        )
        gone = before.get("projects", ())
        projects = joined(ours, others, gone, newer=newer)
        marks = joined(
            document.get(MARKS_KEY) or {},
            theirs.get(MARKS_KEY) or {},
            before.get("marks", ()),
            newer=newer,
        )
        rest = joined(document, theirs, newer=newer)
        document.update({**rest, "projects": list(projects.values())})
        if marks or MARKS_KEY in document:
            document[MARKS_KEY] = marks
        return {"projects": list(projects), "marks": list(marks)}

    return update_document(join, user_id=target)


def _prefs(
    source: int | None, target: int | None, gone: Collection[str], newer: bool
) -> list[str]:
    ours, theirs = (_chosen(load_prefs(user)) for user in (target, source))
    prefs = joined(ours, theirs, gone, newer=newer)
    dropped = dict.fromkeys(ours.keys() - prefs.keys())
    save_prefs({**prefs, **dropped}, user_id=target)
    merge_devices(source, target)
    return list(prefs)


def _chosen(prefs: Mapping[str, Any]) -> dict[str, Any]:
    """The preferences that differ from those of a new KT."""
    return {
        key: value
        for key, value in prefs.items()
        if key not in DEFAULTS or value != DEFAULTS[key]
    }


def _creatures(
    source: int | None, target: int | None, gone: Collection[str], newer: bool
) -> list[str]:
    ours, theirs = (Records.at(_sessions_of(user)) for user in (target, source))
    ours.take_over(theirs, lambda one, other: joined(one, other, gone, newer=newer))
    return ours.keys()


def _sessions_of(user_id: int | None) -> Path:
    return shared_session_dir() if user_id is None else user_session_dir(user_id)


def _file() -> Path:
    return config_dir() / "users" / "carried_over.json"


def _known() -> dict[str, Any]:
    """The account that has them now, None for no account, and what went there."""
    known = read_json(_file())
    return known if isinstance(known, dict) else {}


__all__ = ["carried_to", "carry_over", "joined"]
