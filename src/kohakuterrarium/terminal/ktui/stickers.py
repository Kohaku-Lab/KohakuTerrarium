"""``/sticker``: choose a sticker by its words and send it; a terminal shows the words."""

import asyncio
from typing import Any

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.stickers import shelf
from kohakuterrarium.stickers.offer import BYTES, fetch
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.fetching.errors import FetchError, UnreachableError
from kohakuterrarium.utils.wording.language import system_language

LISTED = 10


async def send_sticker(shell: Any, words: str) -> None:
    """Send the sticker that fits ``words``; without words the user picks one."""
    entry = shell.focused
    stickers = await asyncio.to_thread(shelf)
    if not stickers:
        if not await _download(shell):
            return
        stickers = await asyncio.to_thread(shelf)
    language = system_language()
    if words:
        one = stickers.fitting(words)
        if one is None:
            shell.app.notify(say("no sticker matches these words"), "info")
            return
        shell.send(entry, one.token(language))
        return
    items = [
        {"label": one.words(language), "value": one.token(language)}
        for one in stickers.stickers.values()
    ]
    picked = await shell.panel(
        Picker(
            items=items,
            title=say("Stickers"),
            placeholder=say("type to filter"),
            max_visible=LISTED,
        )
    )
    value = picked.get("value") if isinstance(picked, dict) else picked
    if value:
        shell.send(entry, value)


async def _download(shell: Any) -> bool:
    size = f"{BYTES / 1_000_000:.0f} MB"
    question = say("Download the KT stickers ({size})?", size=size)
    if not await shell.panel(Confirm(question=question, default=True)):
        return False
    try:
        await fetch()
    except UnreachableError:
        shell.app.notify(
            say("the stickers cannot be reached right now, try again later"), "error"
        )
        return False
    except FetchError as exc:
        shell.app.notify(
            say("the stickers were not downloaded: {why}", why=exc), "error"
        )
        return False
    return True


__all__ = ["send_sticker"]
