"""Which programs are heard on a desk of a Mac."""

from kohakuterrarium.computer.macos.hand.owners import USERS, Owners


class Playing:
    """The programs the creature started, by the numbers they have for their sound; not
    one in which the user has a window too, as what it plays may be for them."""

    def __init__(self, api, owners: Owners) -> None:
        self._api = api
        self._owners = owners

    def __call__(self, _chosen: set[int]) -> set[int]:
        users = {
            window.process
            for window in self._api.windows()
            if window.layer == 0 and self._owners.kind(window) == USERS
        }
        return {
            number
            for number, process in self._api.sounding().items()
            if self._is_own(process, users)
        }

    def _is_own(self, process: int, users: set[int]) -> bool:
        """Helpers of a program play for it: those below it, and those of the system
        that work in its name."""
        above = {*self._api.lineage(process), self._api.answers_for(process)}
        started = set(filter(self._owners.is_started, above))
        return bool(started) and not (started | {process}) & users
