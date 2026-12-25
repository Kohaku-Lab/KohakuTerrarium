"""Where a plugin stands in the lists of plugins that a user sees.

A plugin says it with ``listed``, a package also in its manifest. An unlisted plugin is
only not shown: configs, commands and the API know it by its name like any other.
"""

from collections.abc import Mapping
from typing import Any

# What a plugin, or its entry in the manifest of a package, says of its place.
SAID = ("listed", "group_order", "settings_at")
_PLACE = ("listed", "group", "group_order", "settings_at")


def place_in_lists(said: Mapping[str, Any]) -> dict[str, Any]:
    """The place that the attributes in ``SAID`` name: whether it is ``listed``, and the
    ``group`` that is one entry with it."""
    listed = said.get("listed", True)
    return {
        "listed": listed is not False and not said.get("replaced_by"),
        "group": listed if isinstance(listed, str) else "",
        "group_order": said.get("group_order") or 0,
        "settings_at": said.get("settings_at") or "",
    }


def same_place(entry: Mapping[str, Any]) -> dict[str, Any]:
    """The place in ``entry``, for a list made from another one."""
    return {key: entry[key] for key in _PLACE if key in entry}
