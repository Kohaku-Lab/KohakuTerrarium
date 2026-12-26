"""What an earlier KT kept of a sub-agent: the whole conversation as one text."""

import json
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.session.store.records.run_facts import (
    INHERITED_COUNT,
    RunKey,
    line_of,
    with_line,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SAID = ":conversation"


def run_before_rows(store: Any, key: RunKey) -> list[dict[str, Any]] | None:
    """What was said in a run that has no rows; None when that is not here."""
    text = store.subagents.get(f"{key.prefix}{_SAID}")
    if not text:
        return None
    text = text.decode() if isinstance(text, bytes) else text
    data = json.loads(text) if isinstance(text, str) else text
    if isinstance(data, list):
        data = {"messages": data}
    whole = Conversation.from_json(json.dumps(data))
    return whole.to_messages(preserve_pending_tail=True, include_metadata=True)


def runs_before_rows(store: Any) -> int:
    """Give each run of ``store`` that is one text its rows; returns how many had none.

    One that cannot be read stays as it is.
    """
    done = 0
    for key in store.subagent_keys():
        if f"{key.prefix}{_SAID}" not in store.subagents:
            continue
        try:
            messages = run_before_rows(store, key) or []
        except (ValueError, KeyError, TypeError) as error:
            logger.warning("Run not converted", run=key.prefix, error=str(error))
            continue
        meta = store.load_subagent_meta(*key)
        if not isinstance(meta, dict):
            continue
        # A graph that came of two forks may have two runs of one job.
        line = line_of(meta) or f"{key.name}_{uuid4().hex}"
        meta = with_line(meta, store.run_lines.a_name_like(line))
        # What it has from its creature is mostly in the rows of that.
        forked = key.parent if meta.get(INHERITED_COUNT) else ""
        with store.as_one():
            store.save_subagent(*key, meta, messages, of=forked)
            store.subagents.delete(f"{key.prefix}{_SAID}")
        done += 1
    return done


__all__ = ["run_before_rows", "runs_before_rows"]
