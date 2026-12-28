"""An input on disk while it waits for its turn, so that a crash does not lose it."""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from functools import partial
from typing import Any
from uuid import uuid4

import kohakuterrarium.session.typed_inputs as typed_inputs
from kohakuterrarium.core.given.files import (
    drop_unused,
    as_session_files,
)
from kohakuterrarium.core.host_resources import engine_of
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What a kept input consists of beside its id.
KEPT_FIELDS = ("content", "branch_view", "viewing", "way", "listening")

# Input that still runs; it belongs to the engine and outlives its client.
_running: set[asyncio.Task] = set()
# Those of each creature, by its identity, with the ids of the messages each brings.
_running_of: dict[int, dict[asyncio.Task, tuple[str, ...]]] = {}
_LOOK_SECONDS = 0.02


def run_detached(work: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """Run ``work`` in a task that no client owns."""
    task = asyncio.create_task(work)
    _running.add(task)
    task.add_done_callback(_running.discard)
    return task


def run_input(
    creature: Any, work: Coroutine[Any, Any, Any], *input_ids: str
) -> asyncio.Task:
    """Run the input ``work`` of ``creature``, which :func:`has_input` knows at once."""
    key, task = id(creature), run_detached(work)
    _running_of.setdefault(key, {})[task] = input_ids

    def over(_: asyncio.Task) -> None:
        # Holds the creature, so that its identity is no other's meanwhile.
        left = _running_of[id(creature)]
        del left[task]
        if not left:
            del _running_of[id(creature)]

    task.add_done_callback(over)
    return task


def has_input(creature: Any) -> bool:
    """Whether an input or an answer is on its way to ``creature`` or runs."""
    return id(creature) in _running_of


def is_on_its_way(creature: Any, input_id: str) -> bool:
    """Whether an input was received that neither waits for a turn nor is in one yet."""
    if not any(input_id in ids for ids in _running_of.get(id(creature), {}).values()):
        return False
    agent = creature.agent
    waiting = (pending_id_of(one.event) for one in agent._event_inbox.envelopes())
    return input_id not in (*waiting, *agent.turn_input_ids)


async def until_arrived(creature: Any, input_id: str) -> None:
    """Return once an input that is on its way waits for a turn, is in one or is over."""
    while is_on_its_way(creature, input_id):
        await asyncio.sleep(_LOOK_SECONDS)


class NoClient:
    """Stands in for the client of an input that arrives without one."""

    def put_nowait(self, frame: dict[str, Any]) -> None:
        if frame.get("type") == "error":
            logger.warning("input refused", reason=str(frame.get("content")))


class KeptInput:
    """One input in the session file of its creature.

    Nothing is kept without a session file, and one that cannot be written never
    holds up the input.
    """

    def __init__(self, creature: Any, input_id: str, *, sent_as: str = "") -> None:
        self.input_id = input_id
        self.sent_as = sent_as
        # What to put back after a crash; ``None`` for what must not run again.
        self.entry: dict[str, Any] | None = None
        self._creature = creature

    @classmethod
    def of(cls, creature: Any, entry: dict[str, Any]) -> "KeptInput":
        """The record of an ``entry`` that was read from a session file."""
        kept = cls(creature, entry["id"])
        kept.entry = {key: entry[key] for key in KEPT_FIELDS if key in entry}
        return kept

    async def take(self) -> bool:
        """Write it down; False when the input sent under this id was here before.

        It outlasts a power cut then. The pictures and files of ``entry`` are files of
        the session afterwards.
        """
        inbox = getattr(self._creature.agent, "_event_inbox", None)
        waiting = inbox.envelopes() if inbox is not None else ()
        queued = {pending_id_of(one.event) for one in waiting}
        return await self._on_disk(self._take, queued) is not False

    def _take(self, store: Any, agent: str, queued: set[str]) -> bool:
        entry = None
        if self.entry is not None:
            self.entry["content"] = as_session_files(self.entry["content"], store)
            entry = {"id": self.input_id, **self.entry}
        is_new = typed_inputs.take(
            store, agent, entry, sent_as=self.sent_as, queued=queued
        )
        store.secure()
        return is_new

    async def is_there(self) -> None:
        """Return once what was taken before outlasts a power cut."""
        await self._on_disk(lambda store, _agent: store.secure())

    async def settle(self) -> None:
        await self._on_disk(typed_inputs.settle, self.input_id)

    async def withdraw(self) -> None:
        """Forget an input that was taken back, and the pictures and files only it had."""
        await self._on_disk(self._withdraw, self._waiting())

    def _withdraw(self, store: Any, agent: str, waiting: list[Any]) -> None:
        content = typed_inputs.settle(store, agent, self.input_id)
        store.secure()
        drop_unused(content, store, waiting)

    async def change(self, content: Any) -> None:
        await self._on_disk(self._change, content, self._waiting())

    def _change(self, store: Any, agent: str, content: Any, waiting: list[Any]) -> None:
        content = as_session_files(content, store)
        before = typed_inputs.change(store, agent, self.input_id, content)
        store.secure()
        drop_unused(before, store, waiting)

    def _waiting(self) -> list[Any]:
        """What the creatures of this session file have yet to answer."""
        engine = engine_of(self._creature)
        creatures = engine.list_creatures() if engine is not None else []
        store = getattr(self._creature.agent, "session_store", None)
        agents = [
            one.agent
            for one in creatures or [self._creature]
            if getattr(one.agent, "session_store", None) is store
        ]
        held = [getattr(agent, "unrecorded_contents", ()) for agent in agents]
        return [content for contents in held for content in contents]

    async def leave_unsent(self) -> None:
        """Keep ``entry`` for the user to send or take back."""
        await self._on_disk(self._leave_unsent)

    def _leave_unsent(self, store: Any, agent: str) -> None:
        entry = {"id": self.input_id, "boot_id": "", "ts": 0.0, **(self.entry or {})}
        entry["content"] = as_session_files(entry.get("content"), store)
        typed_inputs.leave_unsent(store, agent, entry)

    async def _on_disk(
        self, act: Callable[..., Any], *args: Any, **options: Any
    ) -> Any:
        store = getattr(self._creature.agent, "session_store", None)
        if store is None:
            return None
        key = record_key(self._creature)
        try:
            return await store.run(act, store, key, *args, **options)
        except Exception as exc:
            logger.warning("a typed input is not on disk", error=str(exc))
            return None


def plain_content(content: Any) -> Any:
    """The content of a message as a session file holds it."""
    return content if isinstance(content, str) else content_parts_to_dicts(content)


async def run_kept(
    creature: Any, entries: list[dict[str, Any]], wake: Callable[[], Awaitable[Any]]
) -> None:
    """Give inputs to a creature without a client, in their order.

    They leave the file afterwards; when the creature cannot start, they are left unsent.
    """
    await give_kept(creature, await keep_inputs(creature, entries), wake)


def send_kept(
    creature: Any, entries: list[dict[str, Any]], wake: Callable[[], Awaitable[Any]]
) -> None:
    """Have :func:`run_kept` give the inputs, which :func:`has_input` knows at once."""
    ids = [entry["id"] for entry in entries]
    run_input(creature, run_kept(creature, entries, wake), *ids)


async def keep_inputs(
    creature: Any, entries: list[dict[str, Any]]
) -> list[tuple[KeptInput, dict[str, Any]]]:
    """Write inputs down as those of this process, for :func:`give_kept`."""
    inputs = [(KeptInput.of(creature, entry), entry) for entry in entries]
    for kept, _ in inputs:
        await kept.take()
    return inputs


async def give_kept(
    creature: Any,
    inputs: list[tuple[KeptInput, dict[str, Any]]],
    wake: Callable[[], Awaitable[Any]],
) -> None:
    """The part of :func:`run_kept` that follows when the inputs are on disk."""
    try:
        await wake()
    except Exception as exc:
        logger.warning("inputs not sent", reason=str(exc))
        for kept, entry in inputs:
            creature.agent.hold_unsent({"id": entry["id"], "content": entry["content"]})
            await kept.leave_unsent()
        return
    # The tasks of gather begin in the order of the inputs, and so do their turns.
    await asyncio.gather(*(_inject(creature, *one) for one in inputs))


async def _inject(creature: Any, kept: KeptInput, entry: dict[str, Any]) -> None:
    options = {key: entry[key] for key in KEPT_FIELDS[1:] if entry.get(key) is not None}
    try:
        ran = await creature.agent.inject_input(
            entry["content"], source="web", pending_id=entry["id"], **options
        )
    except Exception as exc:
        logger.warning("input refused", reason=str(exc))
        ran = True
    if ran:
        await kept.settle()


async def inject_typed(
    creature: Any,
    content: Any,
    source: str,
    input_id: str = "",
    answered: Callable[[], Any] = lambda: None,
) -> bool:
    """Give a creature what was typed at a terminal, as ``Agent.inject_input`` does.

    It stays in the session file until a turn had it, also when this call fails or
    is cancelled. ``input_id`` names it for ``edit_pending`` and ``cancel_pending``.
    ``answered`` is called when its turn is over, before the session file is written.
    """
    kept = KeptInput(creature, input_id or uuid4().hex)
    if not (isinstance(content, str) and content.startswith("/")):
        kept.entry = {"content": plain_content(content)}
        await kept.take()
        content = kept.entry["content"]
    ran = await creature.agent.inject_input(
        content, source=source, pending_id=kept.input_id
    )
    answered()
    if ran:
        await kept.settle()
    return ran


def send_unsent(engine: Any, creature: Any, input_ids: list[str]) -> list[str]:
    """Give messages that were not sent to their creature; the ids that were there."""
    taken = [creature.agent.take_unsent(one) for one in input_ids]
    entries = [entry for entry in taken if entry is not None]
    if entries:
        send_kept(creature, entries, partial(engine.wake, creature))
    return [entry["id"] for entry in entries]


def drop_unsent(creature: Any, input_id: str) -> bool:
    """Discard a message that was not sent; False when it is there no more."""
    if creature.agent.take_unsent(input_id) is None:
        return False
    run_detached(KeptInput(creature, input_id).withdraw())
    return True


__all__ = [
    "KeptInput",
    "NoClient",
    "drop_unsent",
    "has_input",
    "is_on_its_way",
    "give_kept",
    "inject_typed",
    "keep_inputs",
    "plain_content",
    "run_detached",
    "run_input",
    "until_arrived",
    "run_kept",
    "send_kept",
    "send_unsent",
]
