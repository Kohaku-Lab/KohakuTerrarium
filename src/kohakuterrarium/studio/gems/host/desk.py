"""What the plugin of a Gem works with: its words, its list, and the whole KT."""

from typing import Any, Callable

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.work import WorkItem
from kohakuterrarium.studio.gems.rhythm.times import parse_wake, say_time, zone_of
from kohakuterrarium.studio.gems.talk.prompt import prompt
from kohakuterrarium.studio.gems.talk.wake_text import work_lines
from kohakuterrarium.studio.gems.watch.watcher import Watcher
from kohakuterrarium.studio.manage.caller import Caller, Outcome
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.manage.targets import (
    find_running,
    session_name,
    session_path,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

GEM_STATES = ("idea", "open", "waiting", "done", "dropped")
DID_KEPT = 200


class Desk:
    """The book of a Gem, and the way of its tools to :class:`Manage`."""

    def __init__(
        self,
        service: Any,
        folder: GemFolder,
        gem: Gem,
        manage: Manage,
        watcher: Watcher,
        now: Callable[[], float],
        home: Callable[[], str],
        changed: Callable[[], None],
    ) -> None:
        self._service = service
        self._folder = folder
        self._gem = gem
        self._manage = manage
        self._watcher = watcher
        self._now = now
        self._home = home
        self._changed = changed
        self.agent: Any = None
        # Its chat apps; set by the Gem.
        self.places: Any = None
        # What it did since the wake began, for the diary.
        self.did: list[dict[str, Any]] = []

    # For the plugin

    def belongs_to(self, agent: Any) -> bool:
        return agent is not None and agent is self.agent

    def prompt(self) -> str:
        return "\n\n".join(filter(None, (prompt(self._gem), self.places.prompt())))

    async def call(self, name: str, args: dict[str, Any]) -> Outcome:
        """Carry out one tool call of the Gem."""
        caller = Caller("gem", self._gem.id, self._gem.name, home=self._home())
        outcome = await self._manage.call(
            caller, name, args, book=self, worker=self._gem.settings.worker
        )
        if outcome.did:
            self.did = [*self.did, {"at": self._now(), **outcome.did}][-DID_KEPT:]
        self._changed()
        return outcome

    # The book

    def tell(self, text: str, files: list[str]) -> Outcome:
        result = self._folder.results.add(
            text, now=self._now(), settings=self._gem.settings, files=files
        )
        self.places.told(result)
        when = ""
        if result["ring_at"] > self._now():
            zone = zone_of(self._gem.settings.timezone)
            when = f"; it rings at {say_time(result['ring_at'], zone)}"
        return Outcome(
            f"The user has it{when}.",
            did={"do": "told", "result": result["id"], "text": text},
        )

    def post(self, address: str, text: str, files: list[str]) -> Outcome | None:
        return self.places.post(address, text, files)

    def follow(self, path: str, *, always: bool) -> None:
        self._watcher.follow(path, always=always)

    def unfollow(self, path: str) -> None:
        self._watcher.unfollow(path)

    def work(self, args: dict[str, Any]) -> Outcome:
        """Show the list, change an entry of it, or choose the next wake-up."""
        given = {key: args[key] for key in args if args[key] not in (None, "")}
        item_id, what = given.get("item"), given.get("what")
        if not given:
            return Outcome(self.show())
        if not item_id and not what:
            return self._choose_wake(given)
        values = self._values(given)
        list_, now = self._folder.work, self._now()
        if item_id:
            item = list_.change(str(item_id).strip(), now=now, by="gem", **values)
        else:
            item = list_.add(values.pop("what"), now=now, by="gem", **values)
        self._listen(item)
        did = {"do": "noted", "item": item.id, "state": item.state, "text": item.what}
        if item.state == "done":
            did["do"] = "finished"
        return Outcome(f"{item.id} is {item.state}.", did=did)

    def show(self) -> str:
        """The open entries as the Gem reads them."""
        zone = zone_of(self._gem.settings.timezone)
        lines = work_lines(self._folder.work, {}, zone)
        return "\n".join(lines) or "Your list is empty."

    def _choose_wake(self, given: dict[str, Any]) -> Outcome:
        if "wake" not in given:
            raise InvalidRequestError(
                "Name an 'item', or say 'what' it is; or give 'wake' alone to choose "
                "your next time"
            )
        state = self._gem.state
        rule = self._rule(given["wake"])
        if rule is None:
            state.chosen_at, state.chosen_for = None, ""
            return Outcome("No time of your own is set. You wake at the usual ones.")
        if rule["kind"] != "once":
            raise InvalidRequestError(
                "Your own next time is one time. For a repeated one add an entry: "
                "what='...', wake='daily 08:30'"
            )
        state.chosen_at = rule["at"]
        state.chosen_for = str(given.get("note") or "")
        at = say_time(rule["at"], zone_of(self._gem.settings.timezone))
        return Outcome(f"You wake at {at}, or earlier when something happens.")

    def _values(self, given: dict[str, Any]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key in ("what", "note"):
            if key in given:
                values[key] = str(given[key])
        if "state" in given:
            if given["state"] not in GEM_STATES:
                raise InvalidRequestError(f"'state' is one of {', '.join(GEM_STATES)}")
            values["state"] = given["state"]
        if "wake" in given:
            values["wake"] = self._rule(given["wake"])
            values["woken_until"] = self._now()
        if "session" in given:
            session_id = find_running(self._service, str(given["session"]).strip())
            if session_id is None or session_id == self._home():
                raise InvalidRequestError(
                    f"No running session {given['session']!r}. A saved one runs again "
                    "when you write to it"
                )
            values["session"] = session_name(self._service, session_id)
            values["session_path"] = session_path(self._service, session_id)
        return values

    def _rule(self, text: Any) -> dict[str, Any] | None:
        if str(text).strip().lower() == "none":
            return None
        zone = zone_of(self._gem.settings.timezone)
        return parse_wake(str(text), self._now(), zone)

    def _listen(self, item: WorkItem) -> None:
        """Hear from the session of an open entry."""
        if item.session_path and item.is_open:
            self._watcher.follow(item.session_path, always=True)


__all__ = ["Desk"]
