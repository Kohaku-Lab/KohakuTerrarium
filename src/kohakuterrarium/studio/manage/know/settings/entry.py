"""One group of settings: what it is for, its value now, and where a person sets it."""

import asyncio
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from kohakuterrarium.studio.identity.ui_prefs import here as prefs_here
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know.settings.write.kinds import Writer
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.page_links import page_address

logger = get_logger(__name__)

NOT_KNOWN = "not known from here"
SET, NOT_SET = "set", "not set"

# Why a manager does not change a group: what ``by_user`` of an entry says.
ACCESS = "Keys, logins and who gets in are in the hands of the user."
NOTHING = "There is nothing to set here."


@dataclass(frozen=True)
class Here:
    """The KT of one account, as its settings are read.

    ``server`` holds what only the server knows (:mod:`api.managers.facts`); it is
    empty where no server runs.
    """

    service: Any
    reach: Reach

    @cached_property
    def server(self) -> dict[str, Any]:
        return dict(self.reach.server())

    @cached_property
    def prefs(self) -> dict[str, Any]:
        """What the user chose for the page: on this computer, where devices differ."""
        return prefs_here(self.reach.user_id)

    @property
    def runs_host(self) -> bool:
        """Whether the user is the one who sets up this KT for everybody."""
        return self.server.get("runs_host", self.reach.user_id is None)

    @property
    def changes_host(self) -> bool:
        """Whether the page lets this user change the KT of everybody without a token."""
        return self.server.get("changes_host", self.runs_host)


Read = Callable[[Here], Any]


@dataclass(frozen=True)
class Entry:
    """A group of settings.

    ``page`` is the address behind ``/?open=``; on the settings page it ends with the
    card to scroll to, and ``cards`` are the others the entry stands for; it is empty
    when no page has it. ``there`` says whether the user has that page now. ``now``
    gives the value in a few words, ``more`` lines of detail; both may be coroutines,
    and plain ones may block. ``guide`` is the page of the
    documentation whose table says where it is set, and ``matters_in`` are others whose
    readers want to know its value. ``host`` marks what only the one
    who runs the KT sees.

    A manager changes the group with ``write`` when its user asks for it; ``own`` marks
    values that belong to the user and not to the whole KT. Where it does not,
    ``by_user`` says why. ``part`` tells
    about one thing of the group, asked for with the name behind its own.
    """

    id: str
    page: str
    about: str
    now: Read
    guide: str
    more: Read | None = None
    host: bool = True
    words: tuple[str, ...] = ()
    cards: tuple[str, ...] = ()
    matters_in: tuple[str, ...] = ()
    there: Callable[[Here], bool] = lambda here: True
    write: Writer | None = None
    own: bool = False
    by_user: str = ""
    part: Callable[[Here, str], list[str]] | None = None

    def may_write(self, here: Here) -> bool:
        """Whether a manager of this user can change it."""
        return self.write is not None and (self.own or here.changes_host)

    def address(self, here: Here) -> str:
        """What a link in a chat needs to open it; empty without a page."""
        return page_address(self.page) if self.page and self.there(here) else ""

    async def value(self, here: Here) -> str:
        return str(await _asked(self.now, here, NOT_KNOWN))

    async def details(self, here: Here) -> list[str]:
        return [] if self.more is None else list(await _asked(self.more, here, []))

    async def untouched(self, here: Here) -> list[str]:
        """What a change of the group does not reach now."""
        leaves = self.write and self.write.leaves
        return list(await _asked(leaves, here, [])) if leaves else []


def setting(section: str, id: str, about: str, now: Read, guide: str, **more: Any):
    """An entry of the settings page, in its section ``section``."""
    return Entry(id, f"settings/{section}/{id}", about, now, guide, **more)


async def _asked(read: Read, here: Here, otherwise: Any) -> Any:
    try:
        if inspect.iscoroutinefunction(read):
            return await read(here)
        return await asyncio.to_thread(read, here)
    except Exception as exc:  # noqa: BLE001 - the other settings can still be told
        logger.warning("A setting could not be read", error=str(exc), exc_info=True)
        return otherwise


def on_off(value: Any) -> str:
    return "on" if value else "off"


def is_set(value: Any) -> str:
    return SET if value else NOT_SET


def counted(names: list[str], most: int = 12) -> str:
    """The names, or as many of them as fit and how many there are more."""
    shown = ", ".join(names[:most])
    return shown + (f" and {len(names) - most} more" if len(names) > most else "")


__all__ = [
    "ACCESS",
    "NOTHING",
    "NOT_KNOWN",
    "Entry",
    "Here",
    "counted",
    "is_set",
    "on_off",
    "setting",
]
