"""What a door knows of the emoji and stickers in its apps, kept in one folder."""

import asyncio
import hashlib
import time
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.chat_app.base import ChatApp, ChatSymbol
from kohakuterrarium.modules.chat_app.names import tokens_in
from kohakuterrarium.studio.chat.record import Place
from kohakuterrarium.studio.chat.symbols.picture import make_small
from kohakuterrarium.utils.file.atomic import read_json, write_atomic, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So many pictures are kept; the one used longest ago goes first.
KEPT = 400
# So many names of a place are told to the creature.
TOLD = 40
FETCH_S = 15


class SymbolShelf:
    """Pictures by the key of their symbol, with how often each was used.

    ``rows`` hold ``app``, ``token``, ``ref``, ``about``, ``file`` (the original),
    ``view`` (for a model), ``used`` and ``at``.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        saved = read_json(folder / "symbols.json")
        self._rows: dict[str, dict[str, Any]] = saved if isinstance(saved, dict) else {}
        # Those a bot may write that nobody has used yet: how to fetch them.
        self._offered: dict[str, tuple[str, ChatApp, ChatSymbol]] = {}
        # Every name that can be written in a place, by its key.
        self._written: dict[str, set[str]] = {}
        self._fetching: dict[str, asyncio.Lock] = {}

    # Pictures

    async def take(self, name: str, app: ChatApp, symbol: ChatSymbol) -> dict[str, Any]:
        """Keep a symbol somebody has used; what a message remembers of it."""
        key = f"{name}/{symbol.key}"
        row = await self._row(key, name, app, symbol)
        row["used"], row["at"] = row["used"] + 1, time.time()
        self._save()
        view = str(self._folder / row["view"]) if row["view"] else ""
        return {"key": key, "token": symbol.token, "view": view, "about": row["about"]}

    async def portrait(self, name: str, app: ChatApp) -> str:
        """The file with the picture of a bot; empty when it has none."""
        content = await asyncio.wait_for(app.portrait(), FETCH_S)
        if not content:
            return ""
        small = await asyncio.to_thread(make_small, content)
        path = self._folder / f"portrait_{name}.{small.ending}"
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(write_atomic, path, content)
        return str(path)

    async def picture(self, key: str) -> tuple[bytes, str]:
        """The original and its kind of file; empty when there is none."""
        row = self._rows.get(key)
        if (row is None or not row["file"]) and key in self._offered:
            row = await self._row(key, *self._offered[key])
        if row is None or not row["file"]:
            return b"", ""
        path = self._folder / row["file"]
        return await asyncio.to_thread(path.read_bytes), path.suffix[1:]

    async def _row(
        self, key: str, name: str, app: ChatApp, symbol: ChatSymbol
    ) -> dict[str, Any]:
        async with self._fetching.setdefault(key, asyncio.Lock()):
            row = self._rows.get(key)
            if row is None or (not row["view"] and symbol.ref is not None):
                row = row or {"used": 0, "about": "", "at": time.time()}
                row |= {"app": name, "token": symbol.token, "ref": symbol.ref}
                row |= await self._fetch(key, app, symbol)
                row["about"] = row["about"] or await _explained(app, symbol)
                self._rows[key] = row
                self._save()
            row["token"] = symbol.token
        self._fetching.pop(key, None)
        return row

    async def _fetch(self, key: str, app: ChatApp, symbol: ChatSymbol) -> dict:
        """The files of a picture; without one the name has to do."""
        if symbol.ref is None:
            return {"file": "", "view": ""}
        try:
            content = await asyncio.wait_for(app.picture(symbol), FETCH_S)
            small = await asyncio.to_thread(make_small, content)
            name = hashlib.sha256(key.encode()).hexdigest()[:16]
            files = {"file": f"{name}.{small.ending}", "view": f"{name}.view.png"}
            for file, data in (("file", content), ("view", small.view)):
                path = self._folder / files[file]
                await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
                await asyncio.to_thread(write_atomic, path, data)
        except Exception as exc:  # noqa: BLE001 - the text is read without it
            logger.warning("The picture of an emoji was not loaded", error=str(exc))
            return {"file": "", "view": ""}
        return files

    # Names

    def seen(self, name: str) -> tuple[ChatSymbol, ...]:
        """What people have used in the app ``name``."""
        return tuple(
            ChatSymbol(row["token"], key.partition("/")[2], row["ref"], row["about"])
            for key, row in self._rows.items()
            if row["app"] == name
        )

    def offer(
        self, name: str, app: ChatApp, place: Place, found: list[ChatSymbol]
    ) -> bool:
        """Note what the bot may write in ``place``; whether the names told change.

        They are chosen anew only when others are there, the ones used most first.
        """
        for symbol in found:
            self._offered[f"{name}/{symbol.key}"] = (name, app, symbol)
        names = sorted({symbol.token for symbol in found})
        self._written[place.key] = set(names)
        state = f"{zlib.crc32(' '.join(names).encode()):x}" if names else ""
        if state == place.names_state:
            return False
        used = {row["token"]: row["used"] for row in self._rows.values()}
        chosen = sorted(names, key=lambda token: -used.get(token, 0))[:TOLD]
        place.names, place.names_state = chosen, state
        return True

    def can_write(self, place: Place, token: str) -> bool:
        return token in self._written.get(place.key, place.names)

    def forget(self, app: ChatApp) -> None:
        """The bot is gone; what was seen stays."""
        self._offered = {k: v for k, v in self._offered.items() if v[1] is not app}

    def used_in(self, text: str) -> None:
        """Count the names in words that are sent."""
        found = set(tokens_in(text, {row["token"] for row in self._rows.values()}))
        for row in self._rows.values():
            if row["token"] in found:
                row["used"] += 1

    def show(self) -> list[dict[str, str]]:
        """Every token that has a picture, with its key; the newest use comes last."""
        rows = {
            symbol.token: key
            for key, (_, _, symbol) in self._offered.items()
            if symbol.ref is not None
        }
        seen = sorted(self._rows.items(), key=lambda pair: pair[1]["at"])
        rows |= {row["token"]: key for key, row in seen if row["file"]}
        return [{"token": token, "key": key} for token, key in rows.items()]

    def _save(self) -> None:
        by_age: Iterable[str] = sorted(self._rows, key=lambda k: self._rows[k]["at"])
        for key in list(by_age)[: max(0, len(self._rows) - KEPT)]:
            row = self._rows.pop(key)
            for name in filter(None, (row["file"], row["view"])):
                (self._folder / name).unlink(missing_ok=True)
        self._folder.mkdir(parents=True, exist_ok=True)
        write_json(self._folder / "symbols.json", self._rows)


async def _explained(app: ChatApp, symbol: ChatSymbol) -> str:
    try:
        return await asyncio.wait_for(app.explain(symbol), FETCH_S)
    except Exception as exc:  # noqa: BLE001 - the name has to do
        logger.debug("An emoji was not explained", error=str(exc))
        return symbol.about


__all__ = ["SymbolShelf"]
