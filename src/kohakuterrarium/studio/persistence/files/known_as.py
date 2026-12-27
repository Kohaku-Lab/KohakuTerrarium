"""What a list calls a session that may have no name (blocking)."""

import re
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.exchange import (
    primary_agent,
    saved_summary,
)
from kohakuterrarium.studio.persistence.session_index.first_said import first_said_in
from kohakuterrarium.terrarium.session.joined_name import NAME_KEYS, title_in_meta
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NAMING_KEYS = (
    *NAME_KEYS,
    "summary",
    "terrarium_name",
    "agents",
    "viewer_default_agent",
)

_RANDOM_END = re.compile(r"(?:[_-](?:fork-)?[0-9a-f]{6,})+\Z")
_NOT_IN_FILE_NAMES = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]+')
_LONGEST_FILE_NAME = 80
_NO_CREATURE = {"graph", "members", "creature"}


def known_as(path: Path, meta: dict[str, Any] | None = None) -> dict[str, str]:
    """``title``: the name of the session at ``path``, else what was said first in it;
    ``creature``: its team or creature. ``meta`` has the ``NAMING_KEYS`` when known.
    """
    try:
        if meta is None:
            meta = read_session_meta(path, keys=NAMING_KEYS)
        title = title_in_meta(meta) or saved_summary(meta)["text"]
        return {
            "title": title or _first_words(path, meta),
            "creature": str(meta.get("terrarium_name") or primary_agent(meta)),
        }
    except Exception as exc:  # noqa: BLE001 - one session does not hide the others
        logger.info("a session tells no name", path=str(path), error=str(exc))
        return {"title": "", "creature": creature_in(path.name.split(".")[0])}


def creature_in(session_id: str) -> str:
    """The creature a session id was made from, or "" when it names none."""
    found = _RANDOM_END.sub("", session_id)
    return "" if found in _NO_CREATURE else found


def title_in(store: SessionStore) -> str:
    """The ``title`` of :func:`known_as` for an open session, or "" when it has none."""
    meta = store.load_meta()
    title = title_in_meta(meta) or saved_summary(meta)["text"]
    return " ".join((title or first_said_in(store, meta)).split())


def file_name_of(title: str, name: str) -> str:
    """``title`` as the name of a file without its ending, else ``name``."""
    words = _NOT_IN_FILE_NAMES.sub(" ", title)[:_LONGEST_FILE_NAME]
    return " ".join(words.split()).strip(" .") or name


def _first_words(path: Path, meta: dict[str, Any]) -> str:
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        return " ".join(first_said_in(store, meta).split())
    finally:
        store.close(update_status=False)


__all__ = ["NAMING_KEYS", "creature_in", "file_name_of", "known_as", "title_in"]
