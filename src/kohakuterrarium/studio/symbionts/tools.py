"""The operations of a manager as an agent outside KT gets them."""

import copy
from typing import Any

from kohakuterrarium.builtins.plugins.gems.specs import TOPICS
from kohakuterrarium.studio.manage.manage import Manage

_WORK = (
    "Keep your list; the user sees it. Use it when you take something on, change it or "
    "finish it. No arguments: shows the list."
)
_TO = "session, session/creature, session/#channel, a question id, or 'user'."
_REPLY_TO = "Id of a channel message, from kt_look."
_FILES = "Full paths on the machine of KT; only to 'user'."
_CHANGE = (
    "Stop, end, move or rename a session, change its creatures or when they wake. Use "
    "it when work must stop, repeat or move."
)


def tools() -> list[dict[str, Any]]:
    """Name, description and parameters; no clock wakes this caller."""
    specs = copy.deepcopy(Manage.tools())
    for spec in specs:
        properties = spec["parameters"]["properties"]
        if spec["name"] == "kt_work":
            spec["description"] = _WORK
            del properties["wake"], properties["figure"]
        elif spec["name"] == "kt_send":
            properties["to"]["description"] = _TO
            properties["files"]["description"] = _FILES
            spec["parameters"]["required"] = ["to", "text"]
            properties["reply_to"]["description"] = _REPLY_TO
            del properties["react"], properties["act"]
        elif spec["name"] == "kt_change":
            spec["description"] = _CHANGE
            properties["args"]["description"] = TOPICS["change"]
    return specs


__all__ = ["tools"]
