"""What the machine of a session last told of it, marked beside the host's copy.

It is about the metadata and the choices for each creature: its settings and the branch
it shows. After a crash the machine sends them again. What was changed in the copy
meanwhile, such as a new name, stays; the rest is taken.
"""

import json
from collections.abc import Collection, Mapping, MutableMapping
from hashlib import blake2b
from typing import Any

from kohakuterrarium.core.config.settings import SETTINGS, saved_settings
from kohakuterrarium.session.conversation.chosen import (
    branch_view_state_key,
    normalize_branch_view,
    saved_branch_views,
)
from kohakuterrarium.session.machines.holder import TOLD_KEY
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def note_told(meta: MutableMapping[str, Any], told: Mapping[str, Any]) -> None:
    """Note in the ``meta`` of a copy that its machine told it ``told``."""
    known = meta.get(TOLD_KEY) or {}
    marks = known | {key: _mark(value) for key, value in told.items()}
    if marks != known:
        meta[TOLD_KEY] = marks


def changed_here(meta: MutableMapping[str, Any], *keys: str) -> None:
    """Have ``keys`` of a copy stay as they are here, also where that is what its machine
    told last: that one may have changed them since and not have said so."""
    known = meta.get(TOLD_KEY) or {}
    marks = {key: mark for key, mark in known.items() if key not in keys}
    if marks != known:
        meta[TOLD_KEY] = marks


def restore_marks(
    meta: MutableMapping[str, Any], before: Mapping[str, str], keys: Collection[str]
) -> None:
    """Give ``keys`` of a copy, whose values were put back, their marks of ``before``."""
    marks = {k: mark for k, mark in (meta.get(TOLD_KEY) or {}).items() if k not in keys}
    marks |= {key: before[key] for key in keys if key in before}
    if marks:
        meta[TOLD_KEY] = marks


def note_choices(store: Any, *, views: bool, settings: bool) -> None:
    """Note that the copy has the shown branches or the settings its machine told."""
    if views or settings:
        rows = _rows(
            saved_branch_views(store) if views else {},
            saved_settings(store) if settings else {},
        )
        note_told(store.meta, rows)


def take_news(store: Any, sent: Mapping[str, Any], views: Any, settings: Any) -> dict:
    """What of the metadata ``sent`` after a crash the copy ``store`` is to take.

    The choices it takes are written here. Those of another session are not taken.
    """
    copy = store.load_meta()
    if sent.get("session_id") != copy.get("session_id"):
        return {}
    marks = copy.get(TOLD_KEY) or {}
    here = _rows(saved_branch_views(store), saved_settings(store))
    rows = _untouched(here, _rows(views, settings), marks)
    for key, value in rows.items():
        store.state[key] = value
    note_told(store.meta, rows)
    return _untouched(copy, sent, marks)


def _untouched(
    copy: Mapping[str, Any], sent: Mapping[str, Any], marks: Mapping[str, str]
) -> dict[str, Any]:
    """What of ``sent`` is new to a copy that has the machine's last word on it.

    A key that was changed or removed there since stays so, and one it has without
    having been told.
    """
    news = {}
    for key, value in sent.items():
        here = copy.get(key)
        same = marks[key] == _mark(here) if key in marks else here is None
        if value is not None and same and _mark(here) != _mark(value):
            news[key] = value
    return news


def _rows(views: Any, settings: Any) -> dict[str, Any]:
    """The choices for all creatures by their keys in the state of a session."""
    rows = {}
    for name, view in (views if isinstance(views, Mapping) else {}).items():
        try:
            normalize_branch_view(view)
        except ValueError:
            logger.warning("branch view of a copy is not valid", creature=name)
        else:
            rows[branch_view_state_key(name)] = view
    for name, chosen in (settings if isinstance(settings, Mapping) else {}).items():
        if isinstance(chosen, Mapping):
            rows |= {f"{name}:{one}": chosen[one] for one in SETTINGS if one in chosen}
    return rows


def _mark(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return blake2b(text.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


__all__ = ["changed_here", "note_choices", "note_told", "restore_marks", "take_news"]
