"""The book of a Symbiont: its list, its words to the user, and whom it hears."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.caller import Outcome
from kohakuterrarium.studio.manage.record.entries import (
    given_values,
    noted,
    work_lines,
)
from kohakuterrarium.studio.manage.watch.watcher import Watcher
from kohakuterrarium.studio.symbionts.record import SymbiontFolder


class SymbiontBook:
    """What :class:`~kohakuterrarium.studio.manage.manage.Manage` asks of its caller."""

    def __init__(
        self,
        service: Any,
        folder: SymbiontFolder,
        watcher: Watcher,
        now: Callable[[], float],
        add: Callable[[dict[str, Any]], Any],
    ) -> None:
        self._service = service
        self._folder = folder
        self._watcher = watcher
        self._now = now
        self._add = add

    def tell(self, text: str, files: list[str]) -> Outcome:
        self._add({"kind": "told", "text": "\n\n".join((text, *files))})
        return Outcome("The user sees it on your page.")

    def post(self, address: str, text: str, files: list[str]) -> Outcome | None:
        """A Symbiont is in no chat app."""
        return None

    def react(self, address: str, emoji: str) -> Outcome:
        """A Symbiont is in no chat app."""
        return Outcome("There is no chat app to react in.", failed=True)

    def follow(self, session_path: str, *, always: bool) -> bool:
        self._watcher.follow(session_path, always=always)
        return True

    def unfollow(self, session_path: str) -> None:
        self._watcher.unfollow(session_path)

    def saw(self, session_path: str, creatures: list[str]) -> None:
        """It is told all the same: it may be waiting for just that news."""

    def work(self, args: dict[str, Any]) -> Outcome:
        """Show the list, or change an entry of it."""
        given = {key: args[key] for key in args if args[key] not in (None, "")}
        if "wake" in given:
            raise InvalidRequestError("'wake' does nothing here: KT cannot wake you")
        items = self._folder.work
        if not given:
            lines = work_lines(items, {})
            return Outcome("\n".join(lines) or "Your list is empty.")
        values, now = given_values(self._service, given, ""), self._now()
        if "item" in given:
            item_id = str(given["item"]).strip()
            item = items.change(item_id, now=now, by="symbiont", **values)
        elif "what" in values:
            item = items.add(values.pop("what"), now=now, by="symbiont", **values)
        else:
            raise InvalidRequestError("Name an 'item', or say 'what' it is")
        if item.session_path and item.is_open:
            self._watcher.follow(item.session_path, always=True)
        return Outcome(f"{item.id} is {item.state}.", did=noted(item))


__all__ = ["SymbiontBook"]
