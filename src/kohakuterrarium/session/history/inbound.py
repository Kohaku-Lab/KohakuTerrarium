"""How a logged message from elsewhere is shown."""

from typing import Any

from kohakuterrarium.llm.message import content_display_text

# The text in the notices of earlier versions: how much of it they hold, and what follows.
_CUT = {"content_preview": (239, "…"), "content": (2000, "")}

# The trigger whose notice tells that the server restarted.
RESTARTED = "server_restart"
# The trigger whose notice tells that the process of the creatures ended.
CRASHED = "creatures_crash"
# The source of the slip that tells which jobs a restart killed and what mail it holds.
JOBS_LOST = "restart"
# The trigger whose notice tells that a model's service answers again.
SERVICE_BACK = "service_back"
# The trigger whose notice tells that a tool the model wanted is in its list now.
NOW_LISTED = "tool_listed"
# The trigger whose notice tells that the output limit cut a tool call.
CALL_CUT = "call_cut"
# The trigger whose notice tells that the output limit cut a thought.
THOUGHT_CUT = "thought_cut"
# The trigger whose notice tells that a tool call came as text and has not run.
CALL_LOST = "call_lost"
# The trigger whose notice tells that the user gave the creature its screen back.
SCREEN_RETURNED = "screen_returned"
# The trigger whose notice tells that the user lets it go on beyond a limit.
MORE_ALLOWED = "more_allowed"
# The source of an input that is this note, in sessions of earlier versions.
_RESTART_SOURCE = "resume"


def as_shown(event: dict) -> dict:
    """An ``inbound_message`` row as the activity row that shows it.

    A message from another creature becomes an ``activity:wire_inbound`` row and
    a firing a ``trigger_fired`` one, the types that sessions of earlier versions
    store; the note of a restart is one too. Every other row, and one without a
    notice, is returned as it is.
    """
    if event.get("type") == "user_input" and event.get("source") == _RESTART_SOURCE:
        return {**event, "type": "trigger_fired", "trigger_id": RESTARTED}
    notice = event.get("notice")
    if event.get("type") != "inbound_message" or not isinstance(notice, dict):
        return event
    activity = str(notice.get("activity") or "")
    kind = activity if activity == "trigger_fired" else f"activity:{activity}"
    shown = {**event, **notice, "type": kind}
    for name, cut in _CUT.items():
        if whole := _whole_of_cut(notice.get(name), event.get("content"), *cut):
            shown[name] = whole
    return shown


def _whole_of_cut(held: Any, read: Any, most: int, mark: str) -> str:
    """The text that an earlier version cut to ``held``, out of what the model read."""
    if (
        not isinstance(held, str)
        or len(held) < most
        or not isinstance(read, str | list)
    ):
        return ""
    begins = held[:most]
    if not held.startswith(mark, most) or (not mark and len(held) != most):
        return ""
    read = content_display_text(read)
    at = read.find(begins)
    return read[at:] if at >= 0 else ""
