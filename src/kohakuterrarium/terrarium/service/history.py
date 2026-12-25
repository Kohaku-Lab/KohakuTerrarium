"""History paging service protocol and local channel reads."""

from typing import Protocol

from kohakuterrarium.session.conversation.continuation import (
    encode_branch_view,
    selected_branch_view,
)
from kohakuterrarium.session.history.paging import page_channels
from kohakuterrarium.session.history.records import history_detail, history_page
from kohakuterrarium.terrarium.channels.answers import add_answers
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.creature.ops import (
    agent_background_job_ids,
    agent_live_job_ids,
)
from kohakuterrarium.terrarium.session.reading import readable_store


class HistoryServiceProtocol(Protocol):
    async def chat_history_page(self, creature_id: str, **kwargs) -> dict: ...

    async def chat_history_detail(self, creature_id: str, **kwargs) -> dict: ...

    async def channel_history_page(
        self, graph_id: str, name: str, **kwargs
    ) -> dict: ...

    async def channel_history_detail(
        self, graph_id: str, name: str, **kwargs
    ) -> dict: ...


def _chat_snapshot(agent) -> list[dict] | None:
    conversation = getattr(getattr(agent, "controller", None), "conversation", None)
    if conversation is None:
        return getattr(agent, "conversation_history", None)
    messages = conversation.snapshot_messages(preserve_pending_tail=True)
    for message in messages:
        if message.get("metadata", {}).get("kind") != "workspace_moved":
            message.pop("metadata", None)
    return messages


def _live_tail(agent) -> dict | None:
    """The part of the running turn the log does not hold yet."""
    read = getattr(getattr(agent, "_session_output", None), "live_tail", None)
    return read() if callable(read) else None


def _open_questions(agent) -> list[dict]:
    """What the creature asks the user, also in turns that a page leaves out."""
    desk = agent.output_router.widgets.questions
    return [
        {"id": event.id, "type": event.type, "payload": event.payload}
        for event in desk.open_events()
    ]


class LocalHistoryServiceMixin:
    async def chat_history_page(self, creature_id: str, **kwargs) -> dict:
        creature, store = self._history_source(creature_id)
        # Only a snapshot page, or a first page that may fall back to one, reads it.
        wants_snapshot = kwargs.get("stream") == "snapshot" or all(
            kwargs.get(key) is None for key in ("before", "after", "history_id")
        )
        envelope = {
            "creature_id": creature_id,
            "session_id": creature.graph_id,
            "branch_view": encode_branch_view(selected_branch_view(creature.agent)),
        }
        envelope["saving"] = getattr(store, "unsaved_since", None) is None
        # Taken in the same step that queues the read, so both describe one moment.
        compaction = getattr(creature.agent, "compact_manager", None)
        envelope["compacting"] = compaction is not None and compaction.is_compacting
        if kwargs.get("before") is None:
            if tail := _live_tail(creature.agent):
                envelope["live"] = tail
            envelope["questions"] = _open_questions(creature.agent)
            if beside := agent_background_job_ids(creature.agent):
                envelope["background_job_ids"] = sorted(beside)
        read_waits = getattr(creature.agent.executor, "call_waits", None)
        if read_waits is not None and (waits := read_waits()):
            envelope["waits"] = waits
        return await store.run(
            history_page,
            store,
            record_key(creature),
            session_id=creature.graph_id,
            snapshot=_chat_snapshot(creature.agent) if wants_snapshot else None,
            is_processing=bool(creature.agent.is_processing),
            live_job_ids=tuple(sorted(agent_live_job_ids(creature.agent))),
            envelope=envelope,
            **kwargs,
        )

    async def chat_history_detail(self, creature_id: str, **kwargs) -> dict:
        creature, store = self._history_source(creature_id)
        return await store.run(
            history_detail,
            store,
            record_key(creature),
            session_id=creature.graph_id,
            snapshot=_chat_snapshot(creature.agent),
            **kwargs,
        )

    def _history_source(self, creature_id: str):
        creature = self._engine.get_creature(creature_id)
        store = getattr(creature.agent, "session_store", None) or readable_store(
            self._engine, creature.graph_id
        )
        if store is None:
            raise KeyError(creature_id)
        return creature, store

    async def channel_history_page(self, graph_id: str, name: str, **kwargs) -> dict:
        envelope = {"session_id": graph_id, "creature_id": f"ch:{name}"}
        store = readable_store(self._engine, graph_id)
        if store is not None:
            page = await store.run(
                history_page,
                store,
                f"ch:{name}",
                session_id=graph_id,
                envelope=envelope,
                **kwargs,
            )
            await add_answers(self._engine, graph_id, store, page["messages"])
            return page
        messages = await self.channel_history(graph_id, name)
        return channel_list_page(messages, graph_id, name, **kwargs)

    async def channel_history_detail(self, graph_id: str, name: str, **kwargs) -> dict:
        store = readable_store(self._engine, graph_id)
        if store is not None:
            return await store.run(
                history_detail, store, f"ch:{name}", session_id=graph_id, **kwargs
            )
        messages = await self.channel_history(graph_id, name)
        return history_detail(
            store,
            f"ch:{name}",
            session_id=graph_id,
            channel_messages=messages,
            **kwargs,
        )


def channel_list_page(messages: list, graph_id: str, name: str, **kwargs) -> dict:
    """Build a bounded response from an already materialized channel list."""
    envelope = {"session_id": graph_id, "creature_id": f"ch:{name}"}
    page = page_channels(
        messages, session_id=graph_id, channel=name, envelope=envelope, **kwargs
    )
    return {**envelope, "events": [], "messages": page.pop("items"), **page}
