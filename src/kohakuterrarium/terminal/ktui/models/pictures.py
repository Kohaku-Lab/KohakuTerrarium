"""Which model draws for a creature, or for every one, and how many of the last pictures go
along: what holds, and choosing it, on this computer and in a server alike.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.builtins.user_commands.model_pictures import last_words
from kohakuterrarium.llm.pictures.choice import CREATURE_DECIDES
from kohakuterrarium.studio.identity.llm.pictures import settings_payload
from kohakuterrarium.studio.sessions.creature.pictures import (
    choose_pictures,
    pictures_of,
)
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.settings.kept import DRAWING
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

logger = get_logger(__name__)

_WHOSE = {
    "here": "chosen in this conversation",
    "creature": "from the creature's config",
    "settings": "as in Settings",
    "nobody": "the one you are signed in to",
}
_FOLLOW, _LAST = "follow", "last"
_COUNTS = (0, 1, 2, 3, 4, 5, 8, 10, 14)


def draws_for(name: str) -> str:
    """What the choice for the creature ``name`` is called."""
    return say("Model for pictures · {name}", name=name)


class Draws:
    def __init__(self, shell: "KtuiShell"):
        self._shell = shell
        # what was read, by creature
        self._told: dict[str, dict[str, Any]] = {}
        # the creatures of which it still holds
        self._fresh: set[str] = set()
        self._loading: set[str] = set()

    def forget(self) -> None:
        """A setting, a key or a sign-in may have changed: all is read again when it is
        looked at, and shown as it was until then."""
        self._fresh.clear()

    def now(self, entry: "Entry") -> dict[str, Any] | None:
        """What :func:`pictures_of` says; None until it is read."""
        return self._told.get(entry.creature.creature_id)

    def words(self, entry: "Entry") -> str:
        """The model and whose choice it is; empty for a creature that does not draw."""
        told = self.now(entry)
        if not told or not told["has"]:
            return ""
        whose = say(_WHOSE[told["whose"]])
        said = f"{told['name']} · {whose}" if told["name"] else say("none yet")
        if told["last_pictures"] != CREATURE_DECIDES:
            count = last_words(say, told["last_pictures"])
            said += f" · {say('Last pictures that go along: {count}', count=count)}"
        return said

    def look(self, entry: "Entry") -> None:
        """Reads it in the background unless it still holds, once at a time."""
        cid = entry.creature.creature_id
        if cid not in self._loading and cid not in self._fresh:
            self._loading.add(cid)
            self._shell.spawn(self._look(entry))

    async def _look(self, entry: "Entry") -> None:
        await self.load(entry)
        self._loading.discard(entry.creature.creature_id)
        self._shell.refresh()

    async def load(self, entry: "Entry") -> None:
        cid, server = entry.creature.creature_id, self._server
        self._fresh.add(cid)
        try:
            if server is None:
                self._told[cid] = await pictures_of(self._service, cid)
            else:
                self._told[cid] = await server.pictures(cid)
        except Exception as exc:
            logger.debug("model for pictures not read", error=str(exc))
            self._told[cid] = {"has": False}

    async def open(self, entry: "Entry") -> None:
        """The choice for one creature, in a list."""
        await self.load(entry)
        told = self.now(entry) or {}
        if not told.get("has"):
            self._shell.app.notify(say("This creature has no tool for pictures."))
            return
        chosen = told["model"] if told["whose"] == "here" else _FOLLOW
        picked = await self._pick(
            draws_for(entry.view.name), chosen, told, say("As in Settings")
        )
        if picked is None:
            return
        await self._save(entry, picked)

    async def open_default(self) -> None:
        """The choice for every creature, in a list."""
        kept = self._shell.kept
        now = kept.now(DRAWING)
        if not now:
            return
        follow = say("the one you are signed in to")
        chosen = now["model"] or _FOLLOW
        picked = await self._pick(
            say("Default model for pictures"), chosen, now, follow
        )
        if picked is None:
            return
        try:
            now = await kept.save(DRAWING, picked)
        except Exception as exc:
            self._shell.app.notify(one_line(reason_of(exc), 300), "error")
            return
        self.forget()
        self._shell.app.notify(default_words(now), "success")
        self._shell.refresh()

    async def _pick(
        self, title: str, chosen: str, now: dict[str, Any], follow: str
    ) -> dict[str, Any] | None:
        """The change that was chosen; None for none."""
        try:
            rows = await self._models()
        except Exception as exc:
            why = reason_of(exc)
            self._shell.app.notify(
                say("could not list models: {why}", why=why), "error"
            )
            return None
        nothing = "" if _draws(now, rows) else say("none yet")
        items = [
            {
                "label": follow,
                "detail": nothing,
                "value": _FOLLOW,
                "current": chosen == _FOLLOW,
            }
        ]
        items += [
            {
                "label": one["name"],
                "detail": one["model"],
                "value": one["selector"],
                "group": one["provider_title"],
                "current": one["selector"] == chosen,
            }
            for one in rows
            if one["available"] or one["selector"] == chosen
        ]
        count = last_words(say, now["last_pictures"])
        items.append(
            {
                "label": say("How many of the last pictures go along…"),
                "detail": count,
                "value": _LAST,
                "group": say("Last pictures"),
            }
        )
        title = one_line(title, self._shell.size[0] - 4)
        picked = await self._shell.panel(Picker(items=items, title=title))
        if not picked:
            return None
        if picked == _LAST:
            return await self._pick_count(now["last_pictures"])
        return {"model": None if picked == _FOLLOW else str(picked)}

    async def _pick_count(self, now: int) -> dict[str, Any] | None:
        counts = (CREATURE_DECIDES, *_COUNTS)
        items = [
            {
                "label": last_words(say, count),
                "value": str(count),
                "current": count == now,
            }
            for count in counts
        ]
        title = say("How many of the last pictures go along…")
        picked = await self._shell.panel(Picker(items=items, title=title))
        return {"last_pictures": int(str(picked))} if picked else None

    async def _save(self, entry: "Entry", changes: dict[str, Any]) -> None:
        cid, server = entry.creature.creature_id, self._server
        notify = self._shell.app.notify
        try:
            if server is None:
                self._told[cid] = await choose_pictures(self._service, cid, changes)
            else:
                self._told[cid] = await server.choose_pictures(cid, changes)
        except Exception as exc:
            logger.warning("model for pictures not changed", error=str(exc))
            notify(one_line(reason_of(exc), 300), "error")
            return
        notify(f"{entry.view.name}: {self.words(entry)}", "success")
        self._shell.refresh()

    async def _models(self) -> list[dict[str, Any]]:
        server = self._server
        if server is None:
            told = await asyncio.to_thread(settings_payload)
        else:
            told = await server.picture_settings()
        return told["models"]

    @property
    def _server(self) -> Any:
        return getattr(self._shell.engine, "remote_service", None)

    @property
    def _service(self) -> LocalTerrariumService:
        return LocalTerrariumService(self._shell.engine)


def _draws(now: dict[str, Any], models: list[dict[str, Any]]) -> bool:
    """Whether a model was chosen or any of ``models`` can be used."""
    return bool(now["model"]) or any(one["available"] for one in models)


def default_words(now: dict[str, Any]) -> str:
    """The setting for every creature, in one line."""
    follow = "the one you are signed in to" if now["usual"] else "none yet"
    model = now["model"] or say(follow)
    count = last_words(say, now["last_pictures"])
    return f"{model} · {say('Last pictures that go along: {count}', count=count)}"


__all__ = ["Draws", "default_words", "draws_for"]
