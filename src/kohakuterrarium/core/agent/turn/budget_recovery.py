"""Replay provider-side context recovery (emergency drop, content repair) on a host."""

import json
from typing import Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.slips import AT_END, SLIPS_KEY, slips_after_drop
from kohakuterrarium.llm.profiles.companies import info
from kohakuterrarium.llm.profiles.types import model_identity_for
from kohakuterrarium.llm.recovery.context_repair import (
    SOUND_PART_TYPES,
    ContextRepair,
    refused_types,
)
from kohakuterrarium.llm.recovery.errors import drop_last_tool_round, said_words
from kohakuterrarium.session.file_note import (
    FILE_NOTE,
    PICTURE_LEFT_OUT,
    file_note_text,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def sync_emergency_drop_conversation(
    agent: Any, messages: list[dict[str, Any]]
) -> None:
    """Synchronize an agent controller after provider-side emergency drop."""
    if hasattr(agent, "controller"):
        apply_emergency_drop(agent.controller.conversation, messages)


def apply_emergency_drop(
    conversation: Conversation, messages: list[dict[str, Any]]
) -> None:
    """Give a conversation the messages a provider kept after dropping a tool round."""
    try:
        before = conversation.snapshot_messages()
        _, retained = drop_last_tool_round(before)
        _keep_dropped_slips(before, retained)
        identities = [msg.pop("metadata", {}) for msg in retained]
        if any(SLIPS_KEY in metadata for metadata in identities):
            # The request has the slips in its text; the conversation does not.
            messages = retained
            identities = [
                _slips_after_deserializer(msg, metadata)
                for msg, metadata in zip(retained, identities)
            ]
        serialized = [_message_to_conversation_json(msg) for msg in messages]
        if retained == messages:
            for msg, metadata in zip(serialized, identities):
                msg["metadata"] = metadata
        data = {
            "messages": serialized,
            "metadata": _metadata_for_messages(conversation, messages),
        }
        conversation.adopt_contents(Conversation.from_json(json.dumps(data)))
    except Exception as exc:
        logger.debug(
            "Failed to sync emergency-drop conversation",
            error=str(exc),
            exc_info=True,
        )


def _keep_dropped_slips(before: list[dict], retained: list[dict]) -> None:
    """Move the slips of dropped messages behind the text that replaced them."""
    pairs = zip(before, retained)
    place = next((i for i, (old, new) in enumerate(pairs) if old != new), None)
    if place is None:
        return
    dropped = before[place : len(before) - len(retained) + place + 1]
    lost = [
        [AT_END, f"\n\n{entry[1].strip()}", *entry[2:]]
        for msg in dropped
        for entry in (msg.get("metadata") or {}).get(SLIPS_KEY) or []
        if len(entry) < 3 or entry[2].get("back") is None
    ]
    if lost:
        retained[place]["metadata"] = {SLIPS_KEY: lost}


def attach_recovery_hooks(agent: Any, llm: Any) -> None:
    """Register an agent's emergency-drop and content-repair sync on a provider."""
    drop_sync = getattr(agent, "_on_provider_emergency_drop", None)
    if drop_sync is not None and hasattr(llm, "on_emergency_drop"):
        llm.on_emergency_drop(drop_sync)
    if hasattr(llm, "on_context_repair"):
        llm.on_context_repair(lambda repair: repair_controller(agent, repair))


def repair_controller(agent: Any, repair: ContextRepair) -> int:
    """Replay a content repair on the agent controller's conversation."""
    controller = getattr(agent, "controller", None)
    if controller is None:
        return 0
    sounds = takes_sounds_out(controller.conversation, repair)
    changed = apply_context_repair(controller.conversation, repair)
    if changed and repair.kind == "strip_media":
        router = getattr(agent, "output_router", None)
        if router is not None:
            note = left_out_note(agent.llm, changed, repair.reason, sounds=sounds)
            tell_note(router, note)
    return changed


def takes_sounds_out(conversation: Conversation, repair: ContextRepair) -> bool:
    """Whether ``repair`` leaves out sounds of ``conversation`` and not pictures."""
    messages = conversation.snapshot_messages(preserve_pending_tail=True)
    return refused_types(messages, repair.reason) == SOUND_PART_TYPES


def left_out_note(
    llm: Any, count: int, reason: str, *, sounds: bool = False
) -> dict[str, Any]:
    """The note that ``llm`` goes on without ``count`` pictures, or sounds, its service
    refused."""
    identity = model_identity_for(llm)
    service = info(identity.provider or identity.provider_name or "").name
    return {
        "kind": PICTURE_LEFT_OUT,
        "count": count,
        "service": service or type(llm).__name__,
        "said": said_words(reason),
        **({"sound": True} if sounds else {}),
    }


def tell_note(router: Any, note: dict[str, Any]) -> None:
    """Show ``note`` as a line of the session and keep it in the log."""
    router.notify_activity(FILE_NOTE, file_note_text(note), metadata={"note": note})


def apply_context_repair(conversation: Conversation, repair: ContextRepair) -> int:
    """Replay a provider content repair on a conversation, keeping message identity.

    Returns how many items the repair changed; ``0`` leaves the conversation as is.
    """
    try:
        snapshot = conversation.snapshot_messages(preserve_pending_tail=True)
        changed, repaired = repair.apply(snapshot)
        if not changed:
            return 0
        sent = {id(msg.get("metadata")): msg["content"] for msg in snapshot}
        messages = []
        for msg in repaired:
            msg = dict(msg)
            metadata = msg.pop("metadata", {}) or {}
            slips = metadata.get(SLIPS_KEY)
            if slips and isinstance(msg["content"], list):
                kept = [
                    part in msg["content"] and _kept_by_deserializer(part)
                    for part in sent[id(metadata)]
                ]
                metadata = {**metadata, SLIPS_KEY: slips_after_drop(slips, kept)}
            serialized = _message_to_conversation_json(msg)
            serialized["metadata"] = metadata
            messages.append(serialized)
        current = conversation._metadata
        data = {
            "messages": messages,
            "metadata": {
                "created_at": current.created_at.isoformat(),
                "updated_at": current.updated_at.isoformat(),
                "message_count": len(messages),
                "total_chars": sum(len(str(m.get("content", ""))) for m in repaired),
            },
        }
        conversation.adopt_contents(Conversation.from_json(json.dumps(data)))
        return changed
    except Exception as exc:
        logger.warning(
            "Failed to replay context repair on the conversation",
            kind=repair.kind,
            error=str(exc),
            exc_info=True,
        )
        return 0


def _kept_by_deserializer(part: Any) -> bool:
    """Whether ``Conversation.from_json`` keeps this serialized content part."""
    return isinstance(part, dict) and part.get("type") in ("text", "image_url", "file")


def _slips_after_deserializer(
    msg: dict[str, Any], metadata: dict[str, Any]
) -> dict[str, Any]:
    slips = metadata.get(SLIPS_KEY)
    content = msg.get("content")
    if not slips or not isinstance(content, list):
        return metadata
    kept = [_kept_by_deserializer(part) for part in content]
    return {**metadata, SLIPS_KEY: slips_after_drop(slips, kept)}


def _message_to_conversation_json(msg: dict[str, Any]) -> dict[str, Any]:
    known = {"role", "content", "name", "tool_call_id", "tool_calls"}
    return {
        "role": msg.get("role"),
        "content": msg.get("content", ""),
        "name": msg.get("name"),
        "tool_call_id": msg.get("tool_call_id"),
        "tool_calls": msg.get("tool_calls"),
        "extra_fields": {k: v for k, v in msg.items() if k not in known},
        "metadata": {},
    }


def _metadata_for_messages(
    conversation: Conversation, messages: list[dict[str, Any]]
) -> dict[str, Any]:
    current = conversation._metadata
    return {
        "created_at": current.created_at.isoformat(),
        "updated_at": current.updated_at.isoformat(),
        "message_count": len(messages),
        "total_chars": sum(len(str(m.get("content", ""))) for m in messages),
    }
