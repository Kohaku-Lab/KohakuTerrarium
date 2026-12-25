"""What a session from elsewhere allowed without a question (requires blocking).

The tools that its user was never asked about, and that a creature goes ahead without
asking, are held back in the file until the user of this KT allows it; a yes to one call is forgotten, so that it is asked again.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from kohakuterrarium.core.config.foreign.parts import (
    Part,
    allowed_part,
    granted_part,
    off_part,
)
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.store.records.allowed import (
    ALLOWED,
    DECIDED,
    FREE,
    GATE,
    GRANTED,
    HELD,
    OWN_WORD,
    word_row,
)

# Whether a part, made of an entry, may be used.
MayUse = Callable[[Part, Any], bool]


def allowed_elsewhere(store: Any, may_use: MayUse) -> tuple[dict, dict]:
    """The decisions about tools that count here, and those that are held back."""
    state = store.state
    decided = {str(tool): [0, True] for tool in state.get(ALLOWED) or ()}
    decided |= _decisions(state.get(DECIDED))
    kept, held = {}, {}
    for tool, one in [*_decisions(state.get(HELD)).items(), *decided.items()]:
        if not one[1] or may_use(allowed_part(tool), None):
            kept[tool] = one
            held.pop(tool, None)
        elif tool not in kept:
            held[tool] = one
    return kept, held


def hold_allowed(
    store: Any, agent_name: str, may_use: MayUse, *, limited: bool
) -> list[Part]:
    """Hold back what is not known here; the parts that stand for it."""
    state = store.state
    kept, held = allowed_elsewhere(store, may_use)
    if held or state.get(HELD):
        state[HELD] = held
        state[DECIDED] = kept
        state[ALLOWED] = sorted(tool for tool, (_, yes) in kept.items() if yes)
    sealed = [allowed_part(tool) for tool, (_, yes) in kept.items() if yes]
    vouch(store, sealed, limited=limited)
    grants = f"{agent_name}{GRANTED}"
    if rows := state.get(grants):
        if may_use(part := granted_part(agent_name, rows), None):
            vouch(store, [part], limited=limited)
        else:
            state[grants] = []
    word = _hold_word(store, agent_name, may_use)
    return [allowed_part(tool) for tool in sorted(held)] + word


def word_elsewhere(store: Any, agent_name: str, may_use: MayUse) -> list[Part]:
    """That ``agent_name`` was to go ahead without asking, when that is held back."""
    part = off_part(GATE, agent_name)
    said = _word(store, agent_name) or store.state.get(_held_word(agent_name))
    return [part] if said and said[0] == FREE and not may_use(part, None) else []


def _hold_word(store: Any, agent_name: str, may_use: MayUse) -> list[Part]:
    state, held = store.state, _held_word(agent_name)
    word, kept = _word(store, agent_name), state.get(held)
    parts = word_elsewhere(store, agent_name, may_use)
    if parts and word and word[0] == FREE:
        state[held], state[word_row(agent_name)] = word, []
    elif kept and not parts:
        state[word_row(agent_name)], state[held] = word or kept, []
    return parts


def _word(store: Any, agent_name: str) -> list[str]:
    """What the user chose for one creature, wherever the gate would read it."""
    shared = f"plugin:{GATE}:{OWN_WORD}"
    rows = (word_row(agent_name), shared, f"{shared}:{agent_name}")
    found = (store.state.get(row) for row in rows)
    return list(next((one for one in found if one is not None), None) or ())


def _held_word(agent_name: str) -> str:
    return f"{HELD}:{agent_name}"


def _decisions(said: Any) -> dict[str, list]:
    return {
        str(tool): list(one)
        for tool, one in (said.items() if isinstance(said, Mapping) else ())
        if isinstance(one, (list, tuple)) and len(one) == 2
    }


def vouch_allowed(store: Any, tools: Iterable[str], *, limited: bool = False) -> None:
    """Have a session say that the user allowed ``tools`` here."""
    vouch(store, map(allowed_part, tools), limited=limited)


def vouch_free(store: Any, agent_name: str, *, limited: bool = False) -> None:
    """Have a session say that the user had ``agent_name`` go ahead here."""
    vouch(store, [off_part(GATE, agent_name)], limited=limited)


__all__ = [
    "allowed_elsewhere",
    "hold_allowed",
    "vouch_allowed",
    "vouch_free",
    "word_elsewhere",
]
