"""The open questions of one session, for a list that does not open it."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.ask.shown import kept_as
from kohakuterrarium.builtins.tools.ask.since import since_asked
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.core.slips.saved import leave_slip
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.output.questions.model import (
    NO,
    SOURCE,
    Answer,
    answer_message,
    split_version_id,
)
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.store import SessionStore


async def since_asked_in(store: Any) -> dict[str, dict[str, str]]:
    """What became of the work each open proposal hands in, by the id of its version.

    Only those with something to tell, see :func:`.since_asked`.
    """
    specs = await store.run(_proposals, store)
    return await asyncio.to_thread(_look, Path(store.artifacts_dir), specs)


def since_asked_at(path: Path) -> dict[str, dict[str, str]]:
    """:func:`since_asked_in` for the file of a session that does not run. Blocking.

    A copy of a session of another machine tells nothing: its files are there.
    """
    if path.parent.name == MIRROR_FOLDER:
        return {}
    store = SessionStore.open_to_read(path)
    try:
        folder, specs = Path(store.artifacts_dir), _proposals(store)
    finally:
        store.close(update_status=False)
    return _look(folder, specs)


async def decline_saved(store: Any, version: str) -> None:
    """The user's "no, or not now" to a question of a session that does not run.

    Its creature reads it with the next message.
    """
    await store.run(_decline, store, version)


def _proposals(store: Any) -> dict[str, dict[str, Any]]:
    found = {}
    for agent, rows in store.open_questions_noted().items():
        for row in rows:
            if row.get("for_user"):
                event = store.last_question_row(agent, row["id"]) or {}
                found[row["id"]] = dict(event.get("spec") or {})
    return found


def _look(folder: Path, specs: dict[str, dict[str, Any]]) -> dict[str, dict[str, str]]:
    found = {}
    for version, spec in specs.items():

        def copy_of(item: dict[str, Any], spec: dict[str, Any] = spec) -> bytes | None:
            if not item.get("sha256"):
                return None
            path = folder / kept_as(item, spec["question_id"])
            return path.read_bytes() if path.is_file() else None

        if now := since_asked(spec, copy_of):
            found[version] = now
    return found


def _decline(store: Any, version: str) -> None:
    for agent, rows in store.open_questions_noted().items():
        if version not in [row["id"] for row in rows]:
            continue
        spec = (store.last_question_row(agent, version) or {}).get("spec") or {}
        said = answer_message(version, spec, Answer(NO, pressed=True))
        slip = Slip(
            said, SOURCE, split_version_id(version)[0], in_summary=True, lasting=True
        )
        leave_slip(store, agent, slip, instead_of=(SOURCE,))
        ended = {"widget_id": version, "reason": "replied", "action_id": NO}
        store.append_event(agent, "widget_close", ended)
        left = [row for row in rows if row["id"] != version]
        store.note_open_questions(agent, left)
        return
    raise NotFoundError("The question has been answered or closed already")


__all__ = ["decline_saved", "since_asked_at", "since_asked_in"]
