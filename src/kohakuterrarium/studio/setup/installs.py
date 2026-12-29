"""What KT installs for the user: it goes on without a screen, and after a restart.

An installation belongs to this process and not to who asked for it. ``setup.json``
remembers what was asked for until it is connected, so a KT that starts again goes on.
"""

import asyncio
import time
from dataclasses import replace
from typing import Any, NamedTuple

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.studio.setup import kept, start, state
from kohakuterrarium.studio.setup.kept import kept_program
from kohakuterrarium.studio.setup.known_programs import PROGRAMS, Program
from kohakuterrarium.studio.setup.problems import Problem, SetupProblem, problem
from kohakuterrarium.studio.setup.programs import (
    install,
    installed,
    not_installed,
    signed_in,
)
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

STARTER = start.STARTER_PACKAGE
# What is being done: the program itself on a phone, then its package.
PROGRAM, PACKAGE = "program", "package"
_LOOK_SECONDS = 0.3
# How long the answer of a program about its login holds.
_KNOWN_SECONDS = 30.0


class Running(NamedTuple):
    """One installation that goes on: bytes, ``total`` 0 while it is not known."""

    name: str
    done: int
    total: int


class _Work:
    """The installation of ``name``: a program of ``PROGRAMS``, or the starter package."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.program: Program | None = PROGRAMS.get(name)
        self.task: asyncio.Task[None] | None = None
        self.step = ""
        self.problem: Problem | None = None
        self._fetching: asyncio.Task[None] | None = None
        self._signed: tuple[float, bool | None] | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    @property
    def shown_name(self) -> str:
        return self.program.name if self.program else STARTER

    @property
    def package(self) -> str:
        return self.program.package if self.program else STARTER

    @property
    def fetched(self) -> dict[str, Any]:
        """How far the program itself is, while it is being fetched."""
        return kept_program(self.program).view() if self.step == PROGRAM else {}

    @property
    def arrived(self) -> tuple[int, int]:
        """Bytes of the program that are here, and of how many."""
        view = self.fetched
        return int(view.get("done", 0)), int(view.get("total", 0))

    def complete(self) -> bool:
        """Whether all of it is here; reads files."""
        if self.program is None:
            return get_package_root(STARTER) is not None
        there = kept_program(self.program)
        return (there is None or bool(there.version)) and installed(self.program)

    def begin(self) -> None:
        there = kept_program(self.program) if self.program else None
        if self.running:
            if self.step == PROGRAM:
                # It may have failed a moment ago, which this work has not seen yet.
                there.begin()
            return
        self.problem = None
        self.step = PROGRAM if there and not there.version else PACKAGE
        if self.step == PROGRAM:
            # Begun here, so that whoever looks next sees it at work.
            there.begin()
        self.task = asyncio.create_task(self._run())

    def stop(self) -> None:
        if self.running:
            self.task.cancel()
        if self.program and (there := kept_program(self.program)):
            there.stop()

    def note_signed_in(self, known: bool | None) -> None:
        self._signed = (time.monotonic(), known)

    def signed_in(self) -> bool | None:
        """What the program says of its login; asks it when that was long ago."""
        if (
            self._signed is None
            or time.monotonic() - self._signed[0] > _KNOWN_SECONDS
            or kept_program(self.program)
            and not self.program.status
        ):
            self.note_signed_in(signed_in(self.program))
        return self._signed[1]

    async def _run(self) -> None:
        try:
            if self.step == PROGRAM:
                await self._fetch_program()
            self.step = PACKAGE
            if self._fetching is None or self._fetching.done():
                self._fetching = asyncio.create_task(self._fetch_package())
                # Whoever waited may have left before it failed.
                self._fetching.add_done_callback(
                    lambda done: done.cancelled() or done.exception()
                )
            # A package that is being written is finished, whoever leaves meanwhile.
            await asyncio.shield(self._fetching)
            if self.program is None:
                await finish(self.name)
        except SetupProblem as failed:
            self.problem = failed.problem
            logger.warning("An installation failed", what=self.name)
        finally:
            self.step = ""

    async def _fetch_program(self) -> None:
        there = kept_program(self.program)
        while there.busy:
            await asyncio.sleep(_LOOK_SECONDS)
        if not there.version:
            fault = there.view()["fault"]
            values = {"program": self.program.name}
            raise problem(
                "program_install", "retry", "other_way", detail=fault, **values
            )

    async def _fetch_package(self) -> None:
        if self.program is not None:
            if not await asyncio.to_thread(installed, self.program):
                await install(self.program)
        else:
            try:
                await asyncio.to_thread(start.prepare_ready_made)
            except Exception as error:
                raise not_installed(STARTER, error) from error
        await asyncio.to_thread(start.lists_changed)


_works: dict[str, _Work] = {}


def _work(name: str) -> _Work:
    if name != STARTER and name not in PROGRAMS:
        raise InvalidRequestError(f"KT does not install {name!r}")
    return _works.setdefault(name, _Work(name))


async def ask_for(name: str) -> None:
    """Remember that the user wants ``name``, until it is connected."""
    _work(name)

    def wanted(old: state.SetupState) -> state.SetupState:
        asked = tuple(dict.fromkeys((*old.asked, name)))
        quiet = tuple(one for one in old.quiet if one != name)
        return replace(old, asked=asked, quiet=quiet)

    await asyncio.to_thread(state.update, wanted)


async def begin(name: str) -> None:
    """Install ``name`` or go on with it; one that is being installed is not begun twice.

    Raises:
        InvalidRequestError: KT installs nothing of this name.
    """
    work = _work(name)
    await ask_for(name)
    work.begin()


async def need(name: str) -> None:
    """:func:`begin`, unless all of it is here."""
    if not await asyncio.to_thread(_work(name).complete):
        await begin(name)


async def bring(name: str) -> None:
    """:func:`begin` and wait for the end; who stops waiting stops nothing.

    Raises:
        SetupProblem: It failed, or somebody stopped it.
    """
    await begin(name)
    work = _work(name)
    await asyncio.wait({work.task})
    if work.problem is not None:
        raise SetupProblem(work.problem)
    if work.task.cancelled():
        raise problem("broken_off", "retry", "other_way")


async def stop(name: str) -> None:
    """Break off an installation, or take back the wish for it. What has arrived stays."""
    _work(name).stop()
    await finish(name)


async def finish(name: str) -> None:
    """Nothing is left to do for ``name``: it was connected, or is not wanted."""
    _work(name).problem = None

    def over(old: state.SetupState) -> state.SetupState:
        asked = tuple(one for one in old.asked if one != name)
        quiet = tuple(one for one in old.quiet if one != name)
        return replace(old, asked=asked, quiet=quiet)

    await asyncio.to_thread(state.update, over)


def hide(name: str) -> None:
    """Say no more on the start page that ``name`` is not finished."""
    _work(name)
    state.update(lambda old: replace(old, quiet=tuple({*old.quiet, name})))


def note_signed_in(name: str, known: bool | None) -> None:
    """What was just heard of the login of the program ``name``."""
    _work(name).note_signed_in(known)


async def go_on() -> None:
    """At the start of KT: go on with what was asked for and is not all here."""
    for name in (await asyncio.to_thread(state.load)).asked:
        if name != STARTER and name not in PROGRAMS:
            continue
        if not await asyncio.to_thread(_work(name).complete):
            _work(name).begin()
        elif name == STARTER:
            await finish(name)


async def close() -> None:
    """At the end of KT: what runs is broken off and stays asked for."""
    running = [work.task for work in _works.values() if work.running]
    for work in _works.values():
        if work.running:
            work.stop()
    await asyncio.gather(*running, return_exceptions=True)
    _works.clear()


def running() -> list[Running]:
    """What is being installed now, for a line that says so; reads no file."""
    return [
        Running(work.shown_name, *work.arrived)
        for work in _works.values()
        if work.running
    ]


def is_at_work() -> bool:
    """Whether something is being installed, or a program waits for its login."""
    return bool(running()) or kept.is_at_work()


def rows(lang: str) -> list[dict[str, Any]]:
    """What was asked for and is not finished, each with its state and one sentence.

    ``state`` is ``installing``, with ``fault`` while it cannot reach the maker and waits,
    ``waiting`` when nobody goes on with it, ``failed`` with its ``problem``, ``sign_in``
    when only the login is missing, or ``ready`` when no model has answered yet. Reads
    files and may ask a program.
    """
    known = state.load()
    names = [name for name in known.asked if name == STARTER or name in PROGRAMS]
    return [_row(_work(name), lang, name in known.quiet) for name in names]


def _row(work: _Work, lang: str, hidden: bool) -> dict[str, Any]:
    now = _state(work)
    done, total = work.arrived if now == "installing" else (0, 0)
    fetched = work.fetched if now == "installing" else {}
    stage = "network" if fetched.get("stage") == "waiting" else work.step or PACKAGE
    said = {"installing": stage, "waiting": "open"}.get(now, now)
    window = work.program and kept_program(work.program)
    return {
        "id": work.name,
        "name": work.shown_name,
        "package": work.package,
        "state": now,
        "stage": stage if now == "installing" else "",
        "fault": fetched.get("fault", "") if stage == "network" else "",
        "done": done,
        "total": total,
        "hidden": hidden,
        "signing_in": bool(window and kept.view(work.name)["signing_in"]),
        "signs_in_here": bool(window),
        "command": "" if window or not work.program else work.program.sign_in,
        "text": text(
            f"installs.{said}", lang, program=work.shown_name, package=work.package
        ),
        "problem": work.problem.view(lang) if work.problem else None,
    }


def _state(work: _Work) -> str:
    if work.running:
        return "installing"
    if work.problem is not None:
        return "failed"
    if not work.complete():
        return "waiting"
    if work.program and work.signed_in() is False:
        return "sign_in"
    return "ready"


__all__ = [
    "Running",
    "STARTER",
    "ask_for",
    "begin",
    "bring",
    "close",
    "finish",
    "go_on",
    "hide",
    "is_at_work",
    "note_signed_in",
    "rows",
    "running",
    "stop",
]
