"""Explicit removal of missing local images from completed historical turns."""

import asyncio
import hashlib
import json
import os
import stat
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    ArtifactDeletedError,
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.session.conversation.chosen import live_branch_path
from kohakuterrarium.session.conversation.continuation import require_no_running_jobs
from kohakuterrarium.llm.media.reference import file_reference_path, session_media_path
from kohakuterrarium.session.history.replay import select_live_event_ids
from kohakuterrarium.llm.message import saved_message
from kohakuterrarium.session.readonly.live import read_beside
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.session.store.records.conversation.snapshot import (
    snapshot_tag,
)

# The event fields branch selection and turn eligibility read.
_SELECTION_FIELDS = frozenset(
    {
        "event_id",
        "type",
        "turn_index",
        "branch_id",
        "parent_branch_path",
        "call_id",
        "job_id",
        "origin_known",
    }
)


@dataclass(frozen=True)
class MissingHistoryImage:
    """One missing image occurrence in an identified historical message."""

    message_index: int
    part_index: int
    turn_index: int | None
    url: str
    kind: str = "file"
    repairable: bool = True


def _pair(metadata: dict) -> tuple[int, int] | None:
    turn, branch = metadata.get("turn_index"), metadata.get("branch_id")
    if (
        metadata.get("origin_known") is not False
        and type(turn) is int
        and turn > 0
        and type(branch) is int
        and branch > 0
    ):
        return turn, branch
    return None


def unavailable_images(
    messages: list[dict], *, session_path: str | Path | None = None
) -> dict[int, list[tuple[int, str, str, bool]]]:
    """The unavailable local images of ``messages``, by message index.

    Each is ``(part index, url, kind, missing)``; ``missing`` is False for a
    file that is there but cannot be read.
    """
    found: dict[int, list[tuple[int, str, str, bool]]] = {}
    availability: dict[str, tuple[str, bool] | None] = {}
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for part_index, part in enumerate(content):
            if not isinstance(part, dict) or part.get("type") != "image_url":
                continue
            image = part.get("image_url")
            url = image.get("url") if isinstance(image, dict) else image
            if not isinstance(url, str):
                continue
            if url not in availability:
                availability[url] = _unavailable_image(url, session_path)
            problem = availability[url]
            if problem is not None:
                found.setdefault(index, []).append((part_index, url, *problem))
    return found


def inspect_history_images(
    messages: list[dict],
    events: list[dict],
    branch: dict[int, int],
    current_turn: int,
    *,
    session_path: str | Path | None = None,
    include_completed_tip: bool = False,
) -> list[MissingHistoryImage]:
    """Report unavailable local references and whether each can be replaced."""
    unavailable = unavailable_images(messages, session_path=session_path)
    if not unavailable:
        return []
    live_ids = select_live_event_ids(events, branch_view=branch)
    ended, rejected = set(), set()
    origins: dict[str, set[tuple[int, int]]] = {}
    for event in events:
        if event.get("event_id") not in live_ids:
            continue
        key = (event.get("turn_index"), event.get("branch_id"))
        if event.get("type") in {"tool_call", "subagent_call"} and _pair(event):
            if job_id := job_of(event):
                origins.setdefault(job_id, set()).add(key)
        if event.get("type") == "processing_start":
            ended.discard(key)
        if event.get("type") == "processing_end":
            ended.add(key)
        if event.get("type") in {"processing_error", "activity:interrupt"}:
            rejected.add(key)
    eligible = ended - rejected
    found = []
    open_pair = None
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        metadata = message.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        pair = _pair(metadata)
        feedback = metadata.get("kind") == "tool_results"
        if message.get("role") == "user" and not feedback:
            open_pair = pair
        if message.get("role") == "tool" or feedback:
            identities = (
                metadata.get("job_ids") if feedback else [metadata.get("job_id")]
            )
            pair = pair or open_pair
            if (
                metadata.get("origin_known") is False
                or metadata.get("tool_result_phase") == "pending"
                or not isinstance(identities, (list, tuple))
                or not identities
                or any(origins.get(str(identity)) != {pair} for identity in identities)
            ):
                pair = None
        can_replace = (
            message.get("role") in {"user", "tool"}
            and pair is not None
            and pair in eligible
            and (
                pair[0] < current_turn
                or include_completed_tip
                and pair[0] == current_turn
            )
        )
        for part_index, url, kind, missing in unavailable.get(index, ()):
            found.append(
                MissingHistoryImage(
                    index,
                    part_index,
                    pair[0] if pair else None,
                    url,
                    kind,
                    can_replace and missing,
                )
            )
    return found


def _unavailable_image(
    url: str, session_path: str | Path | None
) -> tuple[str, bool] | None:
    if url.startswith("file://"):
        path = (
            file_reference_path(url)
            if session_path is None
            else session_media_path(url, session_path=Path(session_path))
        )
        if path is None or not path.is_absolute():
            return "file", False
        try:
            return None if _readable_image_path(path) else ("file", False)
        except FileNotFoundError:
            return "file", True
        except (OSError, ValueError):
            return "file", False
    if session_path is not None and url.startswith("/api/sessions/"):
        try:
            path = session_media_path(url, session_path=Path(session_path))
            return None if path and _readable_image_path(path) else ("artifact", False)
        except ArtifactDeletedError:
            return None
        except (NotFoundError, FileNotFoundError):
            return "artifact", True
        except (OSError, ValueError, InvalidRequestError):
            return "artifact", False
    return None


def _readable_image_path(path: Path) -> bool:
    return stat.S_ISREG(path.stat().st_mode) and os.access(path, os.R_OK)


def missing_history_images(
    messages: list[dict],
    events: list[dict],
    branch: dict[int, int],
    current_turn: int,
    *,
    session_path: str | Path | None = None,
) -> list[MissingHistoryImage]:
    """Find repairable occurrences in completed older turns."""
    return [
        item
        for item in inspect_history_images(
            messages, events, branch, current_turn, session_path=session_path
        )
        if item.repairable
    ]


def replace_missing_images(
    messages: list[dict], found: list[MissingHistoryImage]
) -> list[dict]:
    """Replace approved, repairable image parts on a detached conversation."""
    repaired = deepcopy(messages)
    for item in found:
        if not item.repairable:
            continue
        repaired[item.message_index]["content"][item.part_index] = {
            "type": "text",
            "text": (
                f"[Historical image unavailable: {item.url}. The local file is "
                "missing. This request does not include the image. Ask the user "
                "to provide it again if its contents are needed.]"
            ),
        }
    return repaired


def _repair_token(
    path: str,
    agent_name: str,
    tag: dict,
    messages: list[dict],
    found: list[MissingHistoryImage],
) -> str:
    """The confirmation that names one scanned history and its missing images."""
    about = [path, agent_name, tag, len(messages)]
    digest = hashlib.sha256()
    # One message at a time: to encode them all at once holds the interpreter lock.
    for part in (about, *messages, *map(vars, found)):
        digest.update(json.dumps(part, sort_keys=True, ensure_ascii=True).encode())
        digest.update(b"\n")
    return digest.hexdigest()[:24]


def _selection_events(reader: Any, agent_name: str) -> list[dict]:
    return reader.get_event_fields(agent_name, _SELECTION_FIELDS)


async def repair_history_images(
    agent: Any, confirmation: str | None = None
) -> tuple[list[MissingHistoryImage], str]:
    """Preview or confirm a branch-bound repair, persisting before live adoption."""
    async with agent._get_message_mutation_lock():
        await agent._wait_for_history_finalization()
        agent._ensure_history_mutation_idle()
        require_no_running_jobs(agent)
        store = agent.session_store
        if store is None:
            raise ValueError("Image repair requires a persisted session.")
        output = getattr(agent, "_session_output", None)
        if output is not None:
            await output.drain()
        conversation = agent.controller.conversation
        messages = conversation.snapshot_messages(preserve_pending_tail=True)
        branch = live_branch_path(agent)
        turn = agent._turn_index
        tag = snapshot_tag(agent)
        events: list[dict] = []
        if await asyncio.to_thread(
            unavailable_images, messages, session_path=store.path
        ):
            events = await read_beside(store, _selection_events, agent.config.name)

        def scan() -> tuple[list[MissingHistoryImage], str]:
            missing = missing_history_images(
                messages, events, branch, turn, session_path=store.path
            )
            return missing, _repair_token(
                str(store.path), agent.config.name, tag, messages, missing
            )

        found, token = await asyncio.to_thread(scan)
        agent._ensure_history_mutation_idle()
        require_no_running_jobs(agent)
        if (
            agent.controller.conversation is not conversation
            or agent._turn_index != turn
            or live_branch_path(agent) != branch
            or snapshot_tag(agent) != tag
            or conversation.snapshot_messages(preserve_pending_tail=True) != messages
        ):
            raise ConflictError(
                "History changed during the scan. Run /repair-images again."
            )
        if confirmation is None:
            return found, token
        if confirmation != token:
            raise ConflictError(
                "History or missing images changed. Run /repair-images again."
            )
        if not found:
            return found, token
        repaired = replace_missing_images(messages, found)
        pairs = enumerate(zip(messages, repaired))
        conversation.replace(
            {at: saved_message(new) for at, (old, new) in pairs if new != old}
        )
        if output is not None:
            await output.drain()
        store.flush()
        return found, token
