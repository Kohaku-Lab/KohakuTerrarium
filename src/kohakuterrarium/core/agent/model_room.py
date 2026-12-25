"""Follow what the server of a model gives it, and tell the user what is less there."""

import re
from typing import Any

from kohakuterrarium.core.conversation.file_note import (
    CALLS_AS_TEXT,
    LITTLE_ROOM,
    LONG_MESSAGE,
    REQUEST_CUT,
)
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.given.waiting import converter_note
from kohakuterrarium.core.recovery.budget import tell_note
from kohakuterrarium.core.recovery.outage import go_on_event
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.llm.served import LLAMACPP, LMSTUDIO, NAMES, OLLAMA, VLLM, Served
from kohakuterrarium.session.history.inbound import NOW_LISTED

# With fewer tokens of context a creature works, but much is left out.
ENOUGH = 32_000
_WANTED = 32_768
# These answer a request that is too long after they left out a part of it.
_CUTS_SILENTLY = frozenset({OLLAMA, LMSTUDIO})
# What gives a model more context in each program.
_SETTINGS = {
    OLLAMA: "OLLAMA_CONTEXT_LENGTH={}",
    LLAMACPP: "-c {}",
    LMSTUDIO: "Context Length: {}",
    VLLM: "--max-model-len {}",
}


async def follow_model_server(agent: Any) -> None:
    """Take over the context that the server of the model gives it now."""
    learn = getattr(agent.llm, "learn_room", None)
    served = await learn() if callable(learn) else None
    agent.follow_room()
    agent.told_of_model.discard(REQUEST_CUT)
    agent.model_server = served
    if not isinstance(served, Served):
        return
    preset = getattr(agent.llm, "_profile_max_context", 0) or served.room
    most = served.most or preset
    if served.room >= min(most, preset, ENOUGH):
        return
    note = {
        "kind": LITTLE_ROOM,
        "program": NAMES[served.program],
        "model": agent.llm.config.model,
        "room": served.room,
        "most": served.most,
        "setting": _SETTINGS[served.program].format(min(most, _WANTED)),
    }
    _tell_once(agent, note)


def tell_what_was_missing(agent: Any) -> None:
    """Say what the model did without in the request that it has answered."""
    _tell_calls_as_text(agent)
    if (note := converter_note(agent.controller)) is not None:
        tell_note(agent.output_router, {**note, "turn": agent._turn_index})
    served, size = agent.model_server, getattr(agent.controller, "sent_tokens", 0)
    if not isinstance(served, Served) or served.program not in _CUTS_SILENTLY:
        return
    # The size is an estimate, within a quarter of the true one.
    if size <= served.room * 1.3 or REQUEST_CUT in agent.told_of_model:
        return
    agent.told_of_model.add(REQUEST_CUT)
    note = {
        "kind": REQUEST_CUT,
        "program": NAMES[served.program],
        "model": agent.llm.config.model,
        "room": served.room,
        "size": round(size, -2),
    }
    tell_note(agent.output_router, note)


def tell_long_message(agent: Any, size: int) -> None:
    """Say before a request that the model does not get all of a message at once."""
    note = {
        "kind": LONG_MESSAGE,
        "model": agent.llm.config.model,
        "room": room_of(agent.llm).tokens,
        "size": round(size, -2),
    }
    tell_note(agent.output_router, note)


def called_in_vain(agent: Any) -> TriggerEvent | None:
    """What the model reads after an empty answer in which it wanted a tool put aside.

    A server may throw away the call of a tool that the request does not have. The tool
    is in the list from now on; None when the model's thoughts name none.
    """
    registry = agent.registry
    fields = getattr(agent.llm, "last_assistant_extra_fields", None) or {}
    thought = str(fields.get("reasoning") or fields.get("reasoning_content") or "")
    wanted = [name for name in sorted(registry.tools_aside) if _wants(thought, name)]
    if not wanted:
        return None
    for name in wanted:
        registry.ask_for(name)
    agent.refresh_system_prompt()
    listed = ", ".join(f"`{name}`" for name in wanted)
    text = (
        f"[Your answer was empty. {listed} was not in your list of tools and is there "
        "now. Call it, or answer.]"
    )
    return go_on_event(NOW_LISTED, text, f"{', '.join(wanted)} is in the list now")


def _wants(thought: str, name: str) -> bool:
    """Whether ``thought`` speaks of ``name`` as a tool, not as an everyday word."""
    one = re.escape(name)
    spoken = (
        rf"[`'\"]{one}[`'\"(]|\b{one}\(|\b{one}\b (?:tool|function|command)\b"
        rf"|\b(?:tool|function) {one}\b"
    )
    return re.search(spoken, thought) is not None


def _tell_calls_as_text(agent: Any) -> None:
    if getattr(agent.llm, "calls_in_text", False) is True:
        note = {"kind": CALLS_AS_TEXT, "model": agent.llm.config.model}
        _tell_once(agent, note)


def _tell_once(agent: Any, note: dict[str, Any]) -> None:
    said = tuple(note.values())
    if said not in agent.told_of_model and agent.output_router is not None:
        agent.told_of_model.add(said)
        tell_note(agent.output_router, note)


__all__ = [
    "called_in_vain",
    "follow_model_server",
    "tell_long_message",
    "tell_what_was_missing",
]
