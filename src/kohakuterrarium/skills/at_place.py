"""The text of a skill for a creature whose tools work on another computer."""

from typing import Any

from kohakuterrarium.errors import KTError


async def skill_at_place(hands: Any, skill: Any, text: str) -> str:
    """``text`` of ``skill`` with the folders of there; the skill is brought there first.

    ``hands`` is None for a creature that works here: its text stays as it is.
    """
    if hands is None:
        return text
    folders = {}
    if skill.base_dir is not None:
        try:
            folders[skill.base_dir] = await hands.folder_there(skill.base_dir)
        except (KTError, OSError, ValueError) as error:
            text += f"\n\n[The files of this skill could not be brought there: {error}]"
    if skill.project_dir is not None:
        folders[skill.project_dir] = hands.folder
    for here, there in folders.items():
        text = text.replace(str(here), there).replace(here.as_posix(), there)
    return text


__all__ = ["skill_at_place"]
