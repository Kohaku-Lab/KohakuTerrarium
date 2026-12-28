"""Normalize, route, and process inbound Studio attach websocket messages."""

import asyncio
import time
from typing import Any, Awaitable, Callable

from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.llm.media.artifacts import resolve_artifact_url
from kohakuterrarium.llm.message import (
    content_parts_to_dicts,
    normalize_content_parts,
)
from kohakuterrarium.studio.node.attach.event_stream import work_of
from kohakuterrarium.studio.node.find import find_addressed
from kohakuterrarium.terrarium.creature.kept_inputs import (
    KeptInput,
    give_kept,
    is_on_its_way,
    keep_inputs,
    run_detached,
    run_input,
    until_arrived,
)
from kohakuterrarium.terrarium.creature.typed_input import typed_text
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.utils.limits import limits_of, under
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# In the setup of a chat stream: it confirms inputs; in an input: the id to confirm.
CONFIRMS_INPUT = "confirm"
# The frame that confirms an input to the host.
INPUT_TAKEN = "input_taken"
# In an input frame of a client that does not need its pictures and files sent back.
KNOWS_CONTENT = "knows_content"
# In an input frame: the answers to questions that its sender gave before it and that
# the machine is not known to have.
ANSWERS = "answers"
ANSWER_KINDS = frozenset({"ui_reply", "widget_msg"})


def answers_before(frame: dict[str, Any]) -> list[dict[str, Any]]:
    """The answers an input frame carries, in the order they were given."""
    given = frame.get(ANSWERS)
    return [
        one
        for one in (given if isinstance(given, list) else ())
        if isinstance(one, dict) and one.get("type") in ANSWER_KINDS
    ]


def _normalize_input_content(data: dict[str, Any]) -> str | list[dict[str, Any]]:
    """Return a canonical text or content-part payload from a websocket frame.

    A slash line is a string, also when the client sent it as one text part.
    """
    content = data.get("content")
    if isinstance(content, list):
        parts = normalize_content_parts(content) or []
        return typed_text(content_parts_to_dicts(parts))
    if isinstance(content, str):
        return content
    message = data.get("message", "")
    return message if isinstance(message, str) else ""


def _resolve_target(engine: Any, creature: Any, session_id: str, data: dict) -> Any:
    """Resolve the creature addressed by a targeted websocket frame.

    A missing target addresses the creature bound to the connection. An explicit
    display name allows one connection to drive multiple creature tabs. ``KeyError``
    propagates when the named creature does not belong to the session.
    """
    target_name = (data.get("target") or "").strip()
    if not target_name or target_name == creature.name:
        return creature
    return find_addressed(engine, creature.graph_id or session_id, target_name)


def addressed_name(target: Any, name: Any, default: str = "") -> str:
    """The name a client that calls ``target`` ``name`` expects in its frames.

    A client keys its view by the name it knows, so an earlier name is echoed
    back. An id, an alias or no name reads as ``default`` or the current name.
    """
    known = isinstance(name, str) and name.strip() in creature_name_aliases(target)
    return name.strip() if known else default or target.name


def _with_pictures(content: Any, session_path: str) -> Any:
    """``content`` with its pictures in it instead of their files (blocking)."""
    if not isinstance(content, list):
        return content
    parts = content_parts_to_dicts(normalize_content_parts(content) or [])
    for part in parts:
        if picture := part.get("image_url"):
            url = resolve_artifact_url(picture["url"], session_path=session_path)
            part["image_url"] = {**picture, "url": url}
    return parts


async def _give_back(
    kept: KeptInput, content: Any, agent: Any, ack: dict[str, Any], queue: asyncio.Queue
) -> None:
    """Forget the withdrawn input and its pictures, then answer with what it said."""
    path = getattr(getattr(agent, "session_store", None), "path", "")
    with under(limits_of(agent)):
        given = await asyncio.to_thread(_with_pictures, content, path)
    await _answer_after(kept.withdraw(), {**ack, "content": given}, queue)


async def _answer_after(
    change: Awaitable[None], ack: dict[str, Any], queue: asyncio.Queue
) -> None:
    """Answer once a change of a waiting input is on disk."""
    await change
    queue.put_nowait(ack)


def _handle_pending_op(
    data: dict[str, Any],
    msg_type: str,
    engine: Any,
    creature: Any,
    session_id: str,
    queue: asyncio.Queue,
) -> None:
    """Apply ``input_edit`` or ``input_cancel`` to a queued message.

    The operation succeeds only while ``event_id`` remains in the pending buffer;
    otherwise the acknowledgement reports ``status="already_sent"``. One for a message
    that is still on its way into the buffer waits for that. Echoing the
    event ID lets the client reconcile the corresponding queued-message indicator.
    A cancellation with ``give_back`` is answered with what the message said. What was
    changed is on disk before the answer.
    """
    event_id = data.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        return
    try:
        target = _resolve_target(engine, creature, session_id, data)
    except KeyError:
        queue.put_nowait(
            {
                "type": "error",
                "source": (data.get("target") or creature.name),
                "content": f"Cannot route {msg_type}: target creature not found.",
                "ts": time.time(),
            }
        )
        return
    if is_on_its_way(target, event_id):

        async def once_there() -> None:
            await until_arrived(target, event_id)
            _handle_pending_op(data, msg_type, engine, creature, session_id, queue)

        run_detached(once_there())
        return
    if msg_type == "input_edit":
        content = _normalize_input_content(data)
        committed = target.agent.edit_pending(event_id, content)
        ack_type = "input_edit_ack"
        status = "edited" if committed else "already_sent"
    else:
        content = None
        if data.get("give_back"):
            content = target.agent.pending_content(event_id)
        committed = target.agent.cancel_pending(event_id)
        ack_type = "input_cancel_ack"
        status = "cancelled" if committed else "already_sent"
    ack = {
        "type": ack_type,
        "event_id": event_id,
        "status": status,
        "source": addressed_name(target, data.get("target")),
        "ts": time.time(),
    }
    if not committed:
        queue.put_nowait(ack)
        return
    kept = KeptInput(target, event_id)
    if msg_type == "input_edit":
        run_detached(_answer_after(kept.change(content), ack, queue))
    elif content is not None:
        run_detached(_give_back(kept, content, target.agent, ack, queue))
    else:
        run_detached(_answer_after(kept.withdraw(), ack, queue))


async def _process_input(
    agent: Any,
    content: str | list[dict[str, Any]],
    queue: asyncio.Queue,
    source_name: str,
    pending_id: str,
    branch_view: dict | None = None,
    viewing: dict | None = None,
    way: dict | None = None,
    listening: bool = False,
    wake: Callable[[], Awaitable[Any]] | None = None,
    command: Callable[[], Awaitable[dict[str, Any]]] | None = None,
) -> bool:
    """Inject input without blocking the websocket receive loop.

    False when the input is queued; otherwise it ran, was refused or failed.

    ``wake`` runs first and starts the target creature when it is stopped.
    ``command`` runs in place of a turn and returns the frame that answers it,
    which only this client gets.

    Errors and terminal notices use the outbound queue so this task does not need
    direct access to the websocket and inbound frames such as ``ui_reply`` remain
    responsive during a turn.

    A false return means another turn buffered the input for a mid-turn drain. That
    active turn owns the next ``idle`` or ``processing_end`` frame; emitting one here
    would clear the client's processing state too early. The ``input_queued``
    acknowledgement exposes ``pending_id`` for later edit or cancellation.
    """
    try:
        if command is not None:
            answer = await command()
            queue.put_nowait({**answer, "source": source_name, "ts": time.time()})
            _release_client(agent, queue, source_name)
            return True
        if wake is not None:
            await wake()
        said = {"branch_view": branch_view, "viewing": viewing, "way": way}
        said["listening"] = listening or None
        options = {key: value for key, value in said.items() if value is not None}
        processed = await agent.inject_input(
            content, source="web", pending_id=pending_id, **options
        )
    except asyncio.CancelledError:
        raise
    except Exception as e:
        try:
            queue.put_nowait(
                {
                    "type": "error",
                    "source": source_name,
                    "content": str(e),
                    **(
                        {"code": e.code, "status": 409}
                        if isinstance(e, WorkspaceMoveError)
                        else {}
                    ),
                    "ts": time.time(),
                }
            )
        except asyncio.QueueFull:
            logger.debug("input error frame dropped — queue full")
        return True
    if not processed:
        # The active turn owns terminal frames; an early ``idle`` would clear the
        # client's processing state before that turn ends.
        try:
            queue.put_nowait(
                {
                    "type": "input_queued",
                    "source": source_name,
                    "event_id": pending_id,
                    **work_of(agent),
                    "ts": time.time(),
                }
            )
        except asyncio.QueueFull:
            logger.debug("input_queued frame dropped — queue full")
        return False
    _release_client(agent, queue, source_name)
    return True


def put_back(
    creature: Any, inputs: list[dict[str, Any]], *, send: bool
) -> asyncio.Task:
    """Give a restored creature the inputs that waited when its last process ended.

    Without ``send`` they stand in its chat as not sent, like those that already did.
    The task returned is over when all are on disk as those of this process.
    """
    run = [entry for entry in inputs if send and not entry.get("unsent")]
    left = []
    for entry in inputs:
        if entry in run:
            continue
        creature.agent.hold_unsent({"id": entry["id"], "content": entry["content"]})
        left.append(run_detached(KeptInput.of(creature, entry).leave_unsent()))
    ids = [entry["id"] for entry in run]
    return run_input(creature, _put_back(creature, run, left), *ids)


async def _put_back(creature: Any, run: list[dict], left: list[asyncio.Task]) -> None:
    await asyncio.gather(*left)
    if run:
        kept = await keep_inputs(creature, run)
        ids = [entry["id"] for entry in run]
        given = give_kept(creature, kept, creature.wait_restoration_ready)
        run_input(creature, given, *ids)


def _release_client(agent: Any, queue: asyncio.Queue, source_name: str) -> None:
    """Tell the client that nothing runs, unless a turn of the creature does."""
    # A queued turn can start before an older input coroutine resumes.
    work = work_of(agent)
    if work.get("processing", agent.is_processing):
        return
    idle = {"type": "idle", "source": source_name, **work, "ts": time.time()}
    try:
        queue.put_nowait(idle)
    except asyncio.QueueFull:
        logger.debug("idle frame dropped — queue full")
