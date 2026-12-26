"""Give a history that is cut the results that came only behind the cut."""

from collections.abc import Collection
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.conversation.locator import feedback_jobs
from kohakuterrarium.llm.message import saved_message
from kohakuterrarium.session.conversation.source import PreparedHistorySource
from kohakuterrarium.session.history.settled import awaited_answers, settled_answers


def _pair(message: Any) -> tuple[Any, Any]:
    return message.metadata.get("turn_index"), message.metadata.get("branch_id")


def _awaited(
    source: PreparedHistorySource, index: int, told: Collection[str]
) -> dict[str, int]:
    messages = source.conversation.get_messages()[:index]
    return awaited_answers([message.metadata for message in messages], told)


def needs_saved_results(
    agent: Any, source: PreparedHistorySource, index: int, told: Collection[str] = ()
) -> bool:
    """Whether a result before ``index`` is awaited, so the log may hold it."""
    return agent.session_store is not None and bool(_awaited(source, index, told))


def prepare_mutation_prefix(
    agent: Any,
    source: PreparedHistorySource,
    index: int,
    *,
    told: Collection[str] = frozenset(),
    events: list[dict] | None = None,
) -> tuple[PreparedHistorySource, int]:
    """``source`` with the results the log has for what is awaited before ``index``.

    ``told`` are jobs whose results the caller keeps behind the target. Where the target
    itself hands one of them over, the message that began its turn takes its place.
    """
    awaited = _awaited(source, index, told)
    if events is None:
        events = agent.session_store.get_events(agent.config.name)
    answers = settled_answers(events, awaited, source.view)
    others = {at: saved_message(message) for at, message in answers.items()}
    if not others:
        return source, index
    conversation = source.conversation.copy()
    conversation.replace(others)
    messages = conversation.get_messages()
    if not feedback_jobs(messages[index : index + 1]).isdisjoint(awaited):
        index = next(
            at
            for at, message in enumerate(messages)
            if message.role == "user" and _pair(message) == _pair(messages[index])
        )
    return replace(source, conversation=conversation), index


__all__ = ["needs_saved_results", "prepare_mutation_prefix"]
