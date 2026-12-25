"""Where a conversation is cut, and how the summary takes the place of what is before."""

import asyncio
from collections.abc import Sequence
from copy import deepcopy
from datetime import datetime
from itertools import zip_longest
from typing import Any

from kohakuterrarium.core.conversation.elide import estimate_message_tokens
from kohakuterrarium.core.memory.compaction import NOTES_CHARS
from kohakuterrarium.llm.message import create_message

# Whether a summary is followed by a user message it already tells of.
REATTACHED = "compact_reattached"

_COPY_SLICE = 256  # messages copied before the event loop gets its turn


async def detached_copies(messages: list) -> list:
    """Copy ``messages`` while the event loop goes on.

    A message edited meanwhile is copied before or after its edit;
    :func:`same_content` tells afterwards whether the copies are still true.
    """
    copies: list = []
    for start in range(0, len(messages), _COPY_SLICE):
        copies += deepcopy(messages[start : start + _COPY_SLICE])
        await asyncio.sleep(0)
    return copies


def same_content(messages: list, captured: list) -> bool:
    """Whether ``messages`` still say what their detached copies ``captured`` say.

    Covers every field a provider sees, so an edit in place counts; metadata,
    which a turn keeps updating, does not.
    """
    return len(messages) == len(captured) and all(
        map(_says_the_same, messages, captured)
    )


def _says_the_same(live: Any, copy: Any) -> bool:
    fields, copied = vars(live), vars(copy)
    # Equal fields make an equal request; only a difference needs the wire form.
    return all(
        name == "metadata" or value == copied.get(name)
        for name, value in fields.items()
    ) or (live.to_dict() == copy.to_dict())


def splice_conversation(
    conversation: Any,
    boundary: int,
    summary: str,
    compact_round: int,
    expected_content: list | None = None,
    retain_latest_user: bool = False,
    source_path: set[tuple[int, int]] | None = None,
    result_event_ids: set[int] | None = None,
    notes_chars: int = 0,
) -> bool:
    """Atomic splice: replace compact zone with summary message.

    Returns ``False`` (conversation untouched) when the list no
    longer matches what was summarized — the summary LLM call runs
    for a while and a rewind / edit / emergency drop may land in
    the gap. Raises ``ConversationSealedError`` (conversation
    untouched) when a shutdown sealed the conversation.
    """
    conversation.check_writable()
    messages = conversation.get_messages()

    if boundary > len(messages) or boundary <= 1:
        return False
    if expected_content is not None and not same_content(
        messages[1:boundary], expected_content
    ):
        return False
    # The boundary must already be tool-safe (computed BEFORE the
    # summarizer ran — moving it here would keep already-summarized
    # content raw, duplicating it). A tool-result head means the
    # conversation changed shape: reject.
    if boundary < len(messages) and getattr(messages[boundary], "role", None) == "tool":
        return False

    system_msg = messages[0]  # The system prompt survives every compaction round.
    live_zone = messages[boundary:]  # Messages after the boundary remain verbatim.
    retained_user = None
    if retain_latest_user:
        retained_user = next(
            (
                msg
                for msg in reversed(messages[1:boundary])
                if is_real_user_message(msg)
            ),
            None,
        )

    summary_msg = create_message(
        "assistant",
        f"[Previous context summary (compact round {compact_round})]\n\n{summary}",
    )
    # The marker tells a later compaction that this text stands for
    # history, and the recorded inputs are the only proof of what it was
    # written from. ``None`` stays explicit: an unproven summary is not
    # silently reinterpreted as provenance-free legacy data.
    summary_msg.metadata["compact_summary"] = True
    summary_msg.metadata["compact_source_path"] = (
        sorted([t, b] for t, b in source_path) if source_path else None
    )
    summary_msg.metadata["compact_result_event_ids"] = sorted(result_event_ids or ())
    summary_msg.metadata[NOTES_CHARS] = notes_chars
    summary_msg.metadata[REATTACHED] = retained_user is not None
    retained = [retained_user] if retained_user is not None else []
    conversation._messages = [system_msg, summary_msg, *retained, *live_zone]

    # Contain any residual mis-cut once, in memory only. The splice
    # runs MID-TURN: the live tail's final announcement may have
    # results still executing — preserve it or the arriving results
    # become orphans.
    if hasattr(conversation, "prune_orphan_tool_pairs"):
        conversation.prune_orphan_tool_pairs(preserve_pending_tail=True)

    # Update metadata
    conversation._metadata.message_count = len(conversation._messages)
    conversation._metadata.total_chars = conversation.get_context_length()
    conversation._metadata.updated_at = datetime.now()
    return True


def is_real_user_message(msg: Any) -> bool:
    """Return whether a message represents explicit user input."""
    if getattr(msg, "role", None) != "user":
        return False
    metadata = getattr(msg, "metadata", None)
    return not isinstance(metadata, dict) or metadata.get("kind") != "tool_results"


def latest_user_index(messages: list) -> int | None:
    """Index of the newest explicit user message, or None without one."""
    for index in range(len(messages) - 1, 0, -1):
        if is_real_user_message(messages[index]):
            return index
    return None


def select_compact_boundary(
    messages: list,
    keep_recent_turns: int,
    *,
    target_tokens: int | None = None,
    prompt_tokens: int = 0,
    summary_tokens: int = 0,
    unread_limit: int = 0,
    beside_text: Sequence[int] = (),
    scale: float = 1.0,
) -> int:
    """Select the old turn boundary, tightening it only when over budget.

    ``beside_text`` are the tokens that each message takes beside its text.

    Results at the end, which the model has not read, stay when the request then has at
    most ``unread_limit`` tokens. ``scale`` is how many tokens one that is estimated
    here takes in a request.
    """
    n = len(messages)
    boundary = n - count_keep_messages(messages, keep_recent_turns)
    while boundary > 1 and boundary < n and messages[boundary].role == "tool":
        boundary -= 1

    if target_tokens is None:
        return boundary

    sizes = [
        estimate_message_tokens(msg) + more
        for msg, more in zip_longest(messages, beside_text, fillvalue=0)
    ]
    sizes[1:] = [int(size * scale) for size in sizes[1:]]
    estimated_history = sum(sizes)
    fixed_tokens = max(0, prompt_tokens - estimated_history)
    if fixed_tokens + summary_tokens >= target_tokens:
        return boundary
    live_budget = max(1, target_tokens - fixed_tokens - summary_tokens)
    # The splice re-attaches the newest user message that a cut leaves behind.
    reattached = [0, 0]
    for msg, size in zip(messages[1:], sizes[1:]):
        reattached.append(size if is_real_user_message(msg) else reattached[-1])
    live_tokens = sizes[0] + sum(sizes[boundary:])
    if (latest_user_index(messages) or boundary) < boundary:
        live_tokens += reattached[boundary]
    if live_tokens <= live_budget:
        return boundary

    suffix_tokens = sizes[0]
    token_boundary = n
    for index in range(n - 1, 0, -1):
        suffix_tokens += sizes[index]
        if suffix_tokens > live_budget:
            break
        if suffix_tokens + reattached[index] <= live_budget:
            token_boundary = index

    while token_boundary < n and messages[token_boundary].role == "tool":
        token_boundary += 1

    unread = _unread_round_start(messages) if unread_limit else None
    if unread is not None and unread < token_boundary:
        kept = sizes[0] + reattached[unread] + sum(sizes[unread:])
        if fixed_tokens + summary_tokens + kept <= unread_limit:
            token_boundary = unread

    pending_start = _pending_tool_round_start(messages)
    if pending_start is not None:
        token_boundary = min(token_boundary, pending_start)
    return max(boundary, token_boundary)


def _unread_round_start(messages: list) -> int | None:
    """Where the calls begin whose results are the end of the conversation."""
    index = len(messages) - 1
    while index > 0 and messages[index].role == "tool":
        index -= 1
    return index if 0 < index < len(messages) - 1 else None


def _pending_tool_round_start(messages: list) -> int | None:
    result_ids: set[str] = set()
    for index in range(len(messages) - 1, 0, -1):
        msg = messages[index]
        if getattr(msg, "role", None) == "tool":
            tool_call_id = getattr(msg, "tool_call_id", None)
            if tool_call_id:
                result_ids.add(tool_call_id)
            continue
        calls = getattr(msg, "tool_calls", None)
        if getattr(msg, "role", None) == "assistant" and calls:
            call_ids = {call.get("id") for call in calls if call.get("id")}
            if len(call_ids) != len(calls) or not call_ids.issubset(result_ids):
                return index
        return None
    return None


def count_keep_messages(messages: list, keep_recent_turns: int) -> int:
    """Count how many messages from the end to keep (live zone).

    Two-phase policy:

    1. **Walk back ``keep_recent_turns`` user turns.** This is the
       normal case — preserve the recent turns + assistant/tool
       messages between them.

    2. **Half-cap fallback** when phase 1 cannot find enough user
       turns. Without this an agent run with 100 tool calls but
       only 2 user turns would always report ``boundary = 1``
       ("too_short") even though there is plenty to summarise. The
       fallback only applies once the conversation has at least
       ``MIN_COMPACTABLE`` messages so a tiny chat (a couple
       messages) is still considered too small to bother with.
    """
    # Below this many messages the compact zone is so small there
    # is nothing useful to summarise — skip and report ``too_short``.
    MIN_COMPACTABLE = 8

    n = len(messages)
    if n <= 1:
        return 0
    turns = 0
    by_turn_count = 0
    found_target = False
    for msg in reversed(messages):
        by_turn_count += 1
        if is_real_user_message(msg):
            turns += 1
            if turns >= keep_recent_turns:
                found_target = True
                break

    if found_target:
        # Normal path — keep the requested user-turn window plus
        # whatever tool / assistant messages sit inside it.
        return min(by_turn_count, n - 1)

    # Fallback only kicks in when the conversation is long enough
    # that the half-cap leaves a non-trivial compact zone.
    if n < MIN_COMPACTABLE:
        return min(by_turn_count, n - 1)

    half_cap = max(1, n // 2)
    return min(half_cap, n - 1)
