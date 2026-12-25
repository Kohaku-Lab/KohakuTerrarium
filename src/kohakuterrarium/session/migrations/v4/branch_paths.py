"""Read every event of a session being converted; store their branch paths once."""

import time
from collections import Counter
from typing import Any

from kohakuterrarium.session.pearls.record import is_by_others
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.path_codec import NODE_FORMAT_VERSION
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

# Rows are read a few at a time: one may carry megabytes of attachments.
REWRITE_CHUNK = 16
# Stored bytes one (turn, branch) pair of a path takes, roughly.
PAIR_BYTES = 4
# A row is rewritten when its path is at least one part in this many of it.
MIN_SAVING = 16
PROGRESS_SECONDS = 5.0


def _weight(value: Any, limit: int) -> int:
    """Approximate stored bytes of ``value``, counted no further than ``limit``."""
    total = 0
    pending = [value]
    while pending and total <= limit:
        item = pending.pop()
        if isinstance(item, (str, bytes, bytearray)):
            total += len(item)
        elif isinstance(item, dict):
            total += 8 * len(item)
            pending.extend(item.values())
        elif isinstance(item, (list, tuple)):
            total += len(item)
            pending.extend(item)
        else:
            total += 8
    return total


def _worth_rewriting(event: Any) -> bool:
    """Whether storing ``event``'s path as a node frees a real share of its row."""
    path = event.get("parent_branch_path") if isinstance(event, dict) else None
    if not isinstance(path, list):
        return False
    saved = PAIR_BYTES * len(path)
    rest = {key: item for key, item in event.items() if key != "parent_branch_path"}
    return _weight(rest, saved * MIN_SAVING) <= saved * MIN_SAVING


def convert_events(store: SessionStore, *, rewrite: bool) -> Counter[str]:
    """Take damaged event rows out of the copy ``store``; return how many per creature.

    With ``rewrite`` event rows are written back with nodes. A row whose payload
    dwarfs its path is left as it is: both forms are read. The copy also learns
    whether it records that others changed a pearl.
    """
    if rewrite:
        # Stamped before the first write, which is what turns node storage on.
        store.meta["format_version"] = NODE_FORMAT_VERSION
    keys = scan_keys(store.events)
    damaged: list[Any] = []
    rewritten = 0
    pearls_by_others = False
    reported = time.monotonic()
    for start in range(0, len(keys), REWRITE_CHUNK):
        chunk = keys[start : start + REWRITE_CHUNK]
        rows = list(read_values(store.events, chunk, what="event", unreadable=damaged))
        damaged += [key for key, event in rows if not isinstance(event, dict)]
        pearls_by_others = pearls_by_others or any(
            is_by_others(event) for _, event in rows if isinstance(event, dict)
        )
        rows = [row for row in rows if rewrite and _worth_rewriting(row[1])]
        store.events.put_many([(key, dict(event)) for key, event in rows])
        # Committed per batch, so rewritten rows never pile up in memory.
        store.events.flush_cache()
        rewritten += len(rows)
        report_progress("migrating", start + len(chunk), len(keys))
        if time.monotonic() - reported >= PROGRESS_SECONDS:
            reported = time.monotonic()
            logger.info(
                "Migrating session events",
                done=start + len(chunk),
                total=len(keys),
                rewritten=rewritten,
            )
    for key in damaged:
        store.events.delete(key)
    store.note_pearls_by_others(pearls_by_others)
    return Counter(key_text(key).rsplit(":e", 1)[0] for key in damaged)
