"""The operations of a manager as an agent outside KT gets them."""

import copy
from typing import Any

from kohakuterrarium.builtins.plugins.gems.specs import TOPICS
from kohakuterrarium.studio.manage.manage import Manage

_WORK = (
    "Keep your list; the user sees it. Use it when you take something on, change it or "
    "finish it. No arguments: shows the list."
)
_CHANGE = "Change a session or its graph. Use it when work must stop or its shape must change."


def tools() -> list[dict[str, Any]]:
    """Name, description and parameters; no clock wakes this caller."""
    specs = copy.deepcopy(Manage.tools())
    for spec in specs:
        properties = spec["parameters"]["properties"]
        if spec["name"] == "kt_work":
            spec["description"] = _WORK
            del properties["wake"]
        elif spec["name"] == "kt_change":
            spec["description"] = _CHANGE
            properties["args"]["description"] = TOPICS["change"]
    return specs


__all__ = ["tools"]
