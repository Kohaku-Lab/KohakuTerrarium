"""What became of the things a question shows, since it was put to the user."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.deferred import deferred

what_became = deferred("kohakuterrarium.utils.gitview:what_became")

Item = dict[str, Any]


def since_asked(
    spec: dict[str, Any], copy_of: Callable[[Item], bytes | None]
) -> dict[str, str]:
    """What the user may have to know before they answer; mostly nothing.

    ``{"in": branch}`` when each branch it hands in is part of that one already, and
    ``{"gone": name}`` when a branch, file or folder of it does not exist any more.
    ``copy_of`` gives the copy that was made of a shown file. Blocking.
    """
    entered: list[str] = []
    gone = ""
    shown = [one for one in spec.get("show") or () if one.get("kind") == "file"]
    changes = [one for one in shown if one.get("git")]
    for item in changes:
        git = item["git"]
        if git.get("works_at"):
            # It lies on another computer, and looking there takes a line to it.
            continue
        if not os.path.isdir(git["folder"]):
            gone = gone or git["folder"]
            continue
        match _now(git, copy_of(item)):
            case "in":
                entered.append(git["against"])
            case "gone":
                gone = gone or git["branch"]
    if entered and len(entered) == len(changes):
        return {"in": entered[0]}
    for item in shown:
        # The path of a file that was sent to KT is one of another place.
        path = Path(str(item.get("path") or ""))
        away = item.get("works_at")
        if (
            not item.get("git")
            and not away
            and path.is_absolute()
            and not path.exists()
        ):
            gone = gone or str(item["name"])
    return {"gone": gone} if gone else {}


def _now(git: dict[str, str], patch: bytes | None) -> str:
    if patch is None:
        return ""
    try:
        return what_became(git["folder"], git["against"], git["branch"], patch)
    except KTError:
        return ""


__all__ = ["since_asked"]
