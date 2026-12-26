"""A recording of a user, written down."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.voice.choice import VoiceChoice, resolve
from kohakuterrarium.llm.voice.hear import hear
from kohakuterrarium.llm.voice.service import Caller
from kohakuterrarium.llm.voice.sound import Sound
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.identity.llm.voice import words_of
from kohakuterrarium.studio.identity.ui_prefs import language_of
from kohakuterrarium.utils.gitview.head import branch_name
from kohakuterrarium.utils.gitview.repo import find_repo

# What everybody says to KT, and no model knows.
_OF_KT = ("KohakuTerrarium", "Gems", "Pearl", "Symbiont", "sub-agent", "ktui")
# What programmers say in every language. More of them help no model, and one begins to
# recite a long list.
_OF_WORK = (
    *("bug", "commit", "branch", "merge", "rebase", "revert", "diff"),
    *("PR", "API", "token", "prompt", "log"),
)


def branch_of(folder: str) -> str:
    """The Git branch of ``folder``, empty when there is none. Requires blocking."""
    path = Path(folder)
    if not folder or not path.is_absolute() or not path.is_dir():
        return ""
    repo = find_repo(path)
    return (repo and branch_name(repo)) or ""


def names_for(user_id: int | None, here: Iterable[object]) -> list[object]:
    """The names a user may say, the likeliest first: their own words, ``here`` those of
    the conversation, KT, what programmers say, and packages. Requires blocking."""
    packages = [row["name"] for row in list_packages()]
    return [*words_of(user_id), *here, *_OF_KT, *_OF_WORK, *packages]


async def write_down(
    data: bytes,
    *,
    user_id: int | None = None,
    here: Iterable[object] = (),
    folder: str = "",
    language: str = "",
    model: str = "",
) -> dict[str, Any]:
    """The text of the WAV file ``data``, and the ``model`` that heard it.

    ``here`` are names of the conversation the user speaks in, ``folder`` is where it
    works, whose branch is a name too. ``language`` is the spoken one, empty when the
    model has to find out; ``model`` tries another one than the chosen. Raises :class:`~kohakuterrarium.llm.voice.service.VoiceError`.
    """
    caller = Caller(user_id)
    choice: VoiceChoice | None = None
    if model:
        choice = await asyncio.to_thread(resolve, model, caller)
    branch = await asyncio.to_thread(branch_of, folder)
    words = await asyncio.to_thread(names_for, user_id, [*here, branch])
    script = await asyncio.to_thread(language_of, user_id)
    text, used = await hear(
        Sound(data),
        words=words,
        language=language,
        script=script,
        caller=caller,
        choice=choice,
    )
    return {"text": text, "model": used.selector, "name": used.model.title}


__all__ = ["names_for", "write_down"]
