"""The question before a tool call, as every client shows it in the language of its user."""

from typing import Any
from uuid import uuid4

import kohakuterrarium.builtins.plugins.permgate.asking as asking
from kohakuterrarium.builtins.plugins.permgate.arguments import describe_args
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.deeds import approval_question
from kohakuterrarium.utils.wording.signs import signs_shown

ALLOW, ALWAYS, DENY = "allow_once", "allow_session", "deny"

# How far the answer that ends all asking reaches: what the button says, and about whom.
_NEVER = {
    asking.ALL: (
        "Never ask again, in any conversation",
        "no creature in this KT asks any more; Settings turns it back on",
    ),
    asking.MINE: (
        "Never ask again, in any of my conversations",
        "none of your creatures asks any more",
    ),
}


def _never_ask(reach: str) -> dict[str, Any]:
    label, about = _NEVER[reach]
    return {
        "id": asking.NEVER_ASK,
        "label": label,
        "description": about,
        "style": "secondary",
        "reach": reach,
    }


def approval_card(
    tool: str,
    shown: list[dict[str, Any]],
    *,
    always: str,
    ends_asking: str,
    cwd: str = "",
    at: str = "",
    job_id: str = "",
    subagent: str = "",
    surface: str = "modal",
    timeout_s: float | None = None,
) -> OutputEvent:
    """Ask about a call of ``tool`` with the arguments ``shown``, as ``shown_args`` gives them.

    ``always`` is what an "Always allow" holds for; ``ends_asking`` offers the answer
    that ends all asking and says for whom (``ALL`` or ``MINE``); empty offers none. ``at`` names the place the call runs at when that is not the
    computer the creature lives on, and ``cwd`` is a folder of there.
    """
    return OutputEvent(
        type="confirm",
        interactive=True,
        surface=surface,
        id=f"{asking.EVENT_PREFIX}{uuid4().hex[:12]}",
        timeout_s=timeout_s,
        payload={
            "prompt": approval_question(
                {"tool": tool, "args": shown, "subagent": subagent, "at": at}
            ),
            "detail": describe_args(shown),
            "tool": tool,
            "always": always,
            "subagent": subagent,
            "job_id": job_id,
            "args": shown,
            "cwd": signs_shown(cwd),
            **({"at": at} if at else {}),
            "truncated": any("size" in arg for arg in shown),
            "options": [
                {"id": ALLOW, "label": "Allow once", "style": "primary"},
                {
                    "id": ALWAYS,
                    "label": "Always allow",
                    "description": f"{always}, in this session",
                    "style": "secondary",
                },
                {"id": DENY, "label": "Deny", "style": "danger"},
                *([_never_ask(ends_asking)] if ends_asking else []),
            ],
            "default": DENY,
        },
    )


__all__ = ["ALLOW", "ALWAYS", "DENY", "approval_card"]
