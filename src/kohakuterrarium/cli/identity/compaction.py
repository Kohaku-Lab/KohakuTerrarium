"""``kt config compaction``: who summarizes long conversations, and idle ones too."""

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.llm.profiles.compaction.idle import (
    DEFAULT_TOKENS,
    get_compact_when_idle,
    set_compact_when_idle,
)
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.studio.identity.llm.default import choose_compact_model

_NUMBERS = {"on": DEFAULT_TOKENS, "off": 0, "default": 0}


def show_cli() -> int:
    """Print the model for compactions and from where on idle conversations are."""
    tokens = get_compact_when_idle()
    print(f"model: {get_compact_model() or say('the model of each creature')}")
    print(
        f"when_idle: {say('from {tokens} tokens on', tokens=tokens) if tokens else say('off')}"
    )
    return 0


def set_cli(field: str, value: str) -> int:
    """Set ``model`` or ``when_idle``; ``default`` brings the default back."""
    if field == "model":
        _, wrong = choose_compact_model("" if value == "default" else value)
        if wrong:
            print(wrong)
            return 1
        return show_cli()
    try:
        number = int(value) if value.isdecimal() else _NUMBERS.get(value, value)
        set_compact_when_idle(number)
    except ValueError as exc:
        print(reason(exc))
        return 1
    return show_cli()
