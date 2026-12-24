"""Follow what the server of the model gives it, and tell the user what is less there."""

from typing import Any

from kohakuterrarium.core.agent.turn.budget_recovery import tell_note
from kohakuterrarium.llm.served import LLAMACPP, LMSTUDIO, NAMES, OLLAMA, VLLM, Served
from kohakuterrarium.session.file_note import CALLS_AS_TEXT, LITTLE_ROOM

# With fewer tokens of context a creature works, but much is left out.
ENOUGH = 32_000
_WANTED = 32_768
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


def tell_calls_as_text(agent: Any) -> None:
    """Say it when the model takes no tools and writes its calls as text."""
    if getattr(agent.llm, "calls_in_text", False) is True:
        note = {"kind": CALLS_AS_TEXT, "model": agent.llm.config.model}
        _tell_once(agent, note)


def _tell_once(agent: Any, note: dict[str, Any]) -> None:
    said = tuple(note.values())
    if said not in agent.told_of_model and agent.output_router is not None:
        agent.told_of_model.add(said)
        tell_note(agent.output_router, note)


__all__ = ["follow_model_server", "tell_calls_as_text"]
