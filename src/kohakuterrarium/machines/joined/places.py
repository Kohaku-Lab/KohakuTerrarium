"""The workers of this computer that were paired: where each lives, runs and ends.

Everything here reads and writes files or starts programs, and blocks.
"""

import os
import re
from pathlib import Path
from typing import Any

from kohakuterrarium.hosting.at_login.parted import Parted
from kohakuterrarium.hosting.at_login.worker import LoginStart, installed
from kohakuterrarium.laboratory.machine_id import machine_id
from kohakuterrarium.laboratory.pairing.address import shown
from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile
from kohakuterrarium.utils.config_dir import config_path

_NOT_IN_A_FOLDER = re.compile(r"[^\w.-]+")


class Place:
    """One worker of this computer and the host it was paired with."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.file = JoinedFile(home)
        self.start = LoginStart(home)
        # Its worker runs already and takes a new pairing over by itself.
        self.goes_on = False

    @property
    def name(self) -> str:
        return self.start.worker

    def row(self) -> dict[str, Any] | None:
        """How it stands, for the pages; None once it left."""
        joined = self.file.read()
        if joined is None:
            return None
        return {
            "id": joined.id,
            "name": self.name,
            "host": joined.host,
            "address": shown(joined.address),
            **self.file.state(),
            "login": self.start.state(),
        }

    def run(self) -> None:
        """Start it in the background now; one that goes on keeps its creatures at work."""
        if self.goes_on:
            return
        self.start.stop()
        if self.start.state()["on"]:
            self.start.on({}, os.environ)
        else:
            self.start.make_ready(os.environ)
        self.start.start()

    def switch_login(self, on: bool) -> None:
        """Whether it joins again whenever the user logs in; one that runs goes on."""
        if self.start.entries is None:
            return
        if on:
            self.start.on({}, os.environ)
            return
        kept = bool(self.start.order())
        self.start.off()
        if kept:
            # What keeps the running one at work reads its order there.
            self.start.make_ready(os.environ)

    def join_again(self) -> None:
        """Have it come back after its host disconnected it, or after it ended."""
        if self.file.state()["runs"]:
            Parted(self.home).ask_back()
        else:
            self.run()

    def leave(self) -> bool:
        """End it for good; what its creatures wrote stays in the folder. False for one
        in a terminal, which ends there."""
        runs = self.file.state()["runs"]
        self.start.off()
        ended = self.start.stop()
        self.file.forget()
        return ended or not runs


def _homes() -> list[Path]:
    """The folders of the workers of this user, whether paired or with a pass code."""
    own = config_path()
    beside = _beside(own)
    others = sorted(beside.iterdir()) if beside.is_dir() else []
    homes = [own, *others, *(one.home for one in installed())]
    return list(dict.fromkeys(Path(os.path.realpath(home)) for home in homes))


def places() -> list[Place]:
    """Every paired worker of this user."""
    return [Place(home) for home in _homes() if JoinedFile(home).read() is not None]


def known_as() -> list[str]:
    """The ids under which hosts know the workers of this computer."""
    return [known for home in _homes() if (known := machine_id(home))]


def goes_on_as() -> list[str]:
    """The ids among these that a new pairing may go on as: not those of workers with a
    pass code, which stay what they are."""
    homes = [
        one for one in _homes() if not LoginStart(one).settings().get("host_token")
    ]
    return [known for home in homes if (known := machine_id(home))]


def place_of(pairing: str) -> Place | None:
    """The worker with this pairing."""
    found = (one for one in places() if one.file.read().id == pairing)
    return next(found, None)


def pairings() -> list[Joined]:
    """The pairings that this computer has, then those it had until it left."""
    files = [JoinedFile(home) for home in _homes()]
    kept = [joined for one in files if (joined := one.read()) is not None]
    return [*kept, *(joined for one in files for joined in one.left())]


def keep(joined: Joined, name: str, home: Path | None = None) -> Place:
    """Keep a new pairing: in ``home``, in the folder of the worker that this host had
    here before, or in one that is free."""
    place = Place(home or _home_for(joined, name))
    place.goes_on = place.name == name and place.file.state()["runs"]
    place.file.write(joined)
    settings = {"client_name": name, "host_url": "", "host_token": ""}
    place.start.keep_settings(settings)
    Parted(place.home).forget()
    return place


def _home_for(joined: Joined, name: str) -> Path:
    for place in places():
        if place.file.read().host_key == joined.host_key:
            return place.home
    own = config_path()
    if _is_free(own):
        return own
    called = _NOT_IN_A_FOLDER.sub("-", name).strip(".-") or "worker"
    folder, number = _beside(own) / called, 1
    while not _is_free(folder):
        number += 1
        folder = _beside(own) / f"{called}-{number}"
    return folder


def _is_free(home: Path) -> bool:
    """Whether no worker lives in a folder, neither a paired one nor one with a token."""
    start = LoginStart(home)
    taken = JoinedFile(home).read() is not None or start.settings().get("host_token")
    return not taken and start.home not in [one.home for one in installed()]


def _beside(own: Path) -> Path:
    return own.with_name(f"{own.name}-workers")


__all__ = ["Place", "goes_on_as", "keep", "known_as", "pairings", "place_of", "places"]
