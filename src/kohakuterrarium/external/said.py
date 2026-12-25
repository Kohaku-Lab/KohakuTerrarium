"""What was said so far, as text for a program that has no conversation with it."""

from typing import Any

from kohakuterrarium.core.compact.text import extract_message_text

SAID = "said_before"
# Of a longer conversation the newest part is given.
SAID_LETTERS = 100_000

_HEAD = (
    "[This conversation began before you came. What was said in it follows, by the user "
    "and by you, without what your tools returned. It is the past: answer only what comes "
    "after it.{cut}]"
)
_CUT = " Its beginning is too long and is left out."
_END = "[Here ends what was said before.]"


def said_before(messages: list[Any]) -> tuple[str, bool]:
    """The text of ``messages``, and whether its beginning is left out; "" for none."""
    parts, left, cut = [], SAID_LETTERS, False
    for message in reversed(messages):
        text = extract_message_text(message).strip()
        if message.role not in ("user", "assistant") or not text:
            continue
        if len(text) > left:
            cut = True
            if parts:
                break
            text = text[-left:]
        left -= len(text)
        parts.append(f"[{'you' if message.role == 'assistant' else 'user'}]: {text}")
        if cut:
            break
    if not parts:
        return "", False
    head = _HEAD.format(cut=_CUT if cut else "")
    return "\n\n".join([head, *reversed(parts), _END]), cut


__all__ = ["SAID", "said_before"]
