"""What ``adjust_view`` tells the creature, also of the answer of a page.

Only names and values of the page's own vocabulary are taken from an answer.
"""

from typing import Any

from kohakuterrarium.core.incoming.viewing import can_change, changes_said, view_word

_IN_WORDS = "Answer in words, or say where they find it."
GONE = (
    "Nothing changed: the window they wrote in did not answer. It is closed, or loads "
    f"again. {_IN_WORDS}"
)
NO_MESSAGE = (
    "Nothing changed: this turn did not begin with a new message of the user, so there "
    f"is no window to change. {_IN_WORDS}"
)
_START = 60


def from_elsewhere(way: str) -> str:
    """The result when the user wrote where nothing can be changed, such as ktui."""
    if way in ("", "page", "phone"):
        where = "their message came from a place without such views"
    else:
        where = f"they wrote in {way}, which has no such views; the page of KT has them"
    return f"Nothing changed: {where}. {_IN_WORDS}"


def which_window(texts: list[str]) -> str:
    """The result when messages from several windows are in one turn."""
    listed = "; ".join(
        f'{number}: "{" ".join(text.split())[:_START]}"'
        for number, text in enumerate(texts, 1)
    )
    return (
        "Nothing changed: the user wrote in several windows. Call again with `window`, "
        f"the number of the message that asked for this. {listed}"
    )


def _shown(value: Any) -> str:
    """What a page says it shows, as ``tab chat, panel none``."""
    pairs = value.items() if isinstance(value, dict) else ()
    known = [(view_word(name), view_word(now)) for name, now in list(pairs)[:16]]
    return ", ".join(f"{name} {now}" for name, now in known if name and now)


def answer_said(data: Any, change: str, to: str) -> str:
    """The result for the answer of a page, asked to set ``change`` to ``to``."""
    if not isinstance(data, dict):
        return GONE
    now = f"The page shows now: {_shown(data.get('shows')) or 'nothing it can name'}."
    can = changes_said(can_change(data.get("can")))
    can = f"It can change: {can}." if can else "Nothing in it can be changed now."
    match data.get("outcome"):
        case "changed":
            news = f" {can}" if data.get("other") is True else ""
            return (
                f"Done: {change} is {to}. The user sees it, with a line that says so and "
                f"Undo. {now}{news}"
            )
        case "same":
            return f"The page shows that already. {now}"
        case "moved":
            return (
                "Nothing changed: the page has come to show something else since they "
                f"wrote. {now} Call again if they still want this."
            )
        case "unknown":
            return f"Nothing changed: the page has no {change} {to}. {can}"
        case "shown":
            return f"{now} {can}"
        case _:
            return GONE
