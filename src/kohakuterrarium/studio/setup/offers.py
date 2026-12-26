"""The packages KT recommends: what is offered, installed at one press, and put away."""

import asyncio
import shutil
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.studio.identity.ui_prefs import load_prefs, save_prefs
from kohakuterrarium.studio.setup import start
from kohakuterrarium.studio.setup.kept import kept_program
from kohakuterrarium.studio.setup.known_programs import PROGRAMS, Program
from kohakuterrarium.studio.setup.programs import install, installed, not_installed
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

STARTER = start.STARTER_PACKAGE
# The preference that says a package was put away, by its name.
AWAY = "kt.offer.away."


@dataclass(frozen=True)
class Offer:
    """A recommended package; ``program`` is the one it runs, None for the creatures."""

    package: str
    program: Program | None = None

    @property
    def state(self) -> str:
        """``installed``, ``ready`` when it came with this KT, or ``missing``."""
        if self.program:
            return "installed" if installed(self.program) else "missing"
        if get_package_root(self.package) is not None:
            return "installed"
        ready = self.package == STARTER and start.ready_made_available()
        return "ready" if ready else "missing"

    def view(self, lang: str) -> dict[str, Any]:
        """Everything a screen needs to offer it, in ``lang``."""
        state = self.state
        kind = "program" if self.program else "starter"
        values = {"package": self.package, "program": ""}
        title, done = kind, "starter"
        if self.program:
            values["program"] = self.program.name
            done = "creature" if self.program.creature else "model"
            values["creature"] = self.program.creature.rpartition("/")[2]
            if kept_program(self.program):
                title = "kept"
        shown = {
            name: text(f"offer.{key}", lang, **values)
            for name, key in {
                "title": f"{title}.title",
                "detail": f"{kind}.detail",
                "state_text": f"state.{state}",
                "button": f"button.{self._button(state)}",
                "done": f"done.{done}",
                "away": "away",
                "look": "look",
            }.items()
        }
        return {
            "package": self.package,
            "program": self.program.provider if self.program else "",
            "kind": kind,
            "state": state,
            **shown,
        }

    def _button(self, state: str) -> str:
        """A program is connected, which installs its package on the way."""
        if self.program:
            return "program"
        return "ready" if state == "ready" else "missing"


STARTER_OFFER = Offer(STARTER)


def recommended() -> list[Offer]:
    """The packages KT recommends on this machine; on a phone only for programs that are
    on it or that KT installs there."""
    phone = is_mobile_profile()
    usable = [
        p
        for p in PROGRAMS.values()
        if not phone or kept_program(p) or shutil.which(p.command)
    ]
    return [STARTER_OFFER, *(Offer(p.package, p) for p in usable)]


def waiting(*, user_id: int | None = None) -> list[Offer]:
    """What is worth a word to this user: not installed, of use here, not put away."""
    prefs = load_prefs(user_id)
    return [
        offer
        for offer in recommended()
        if not prefs.get(AWAY + offer.package)
        and (offer.program is None or shutil.which(offer.program.command))
        and offer.state != "installed"
    ]


def put_away(package: str, *, user_id: int | None = None) -> None:
    """Never mention ``package`` to this user again."""
    save_prefs({AWAY + _named(package).package: True}, user_id=user_id)


async def take(package: str) -> Offer:
    """Install ``package``, from this KT itself where it came along.

    Raises:
        SetupProblem: It could not be fetched, or no version fits this KT.
    """
    offer = _named(package)
    if offer.program:
        await install(offer.program)
        await asyncio.to_thread(start.lists_changed)
        return offer
    try:
        await asyncio.to_thread(start.prepare_ready_made)
    except Exception as error:
        raise not_installed(package, error) from error
    return offer


def _named(package: str) -> Offer:
    for offer in recommended():
        if offer.package == package:
            return offer
    raise InvalidRequestError(f"KT does not recommend {package!r}")


__all__ = [
    "AWAY",
    "Offer",
    "STARTER",
    "STARTER_OFFER",
    "put_away",
    "recommended",
    "take",
    "waiting",
]
