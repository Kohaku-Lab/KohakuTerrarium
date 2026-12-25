"""Do a checked list of steps on a screen, one after the other."""

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.computer.places.protocol import Region, Screen, Window
from kohakuterrarium.computer.sound.recording import Heard
from kohakuterrarium.computer.steps.beside import NOBODY, Doer, Tell
from kohakuterrarium.computer.steps.conditions import Judge
from kohakuterrarium.computer.steps.kinds import KINDS, READ, STOP
from kohakuterrarium.computer.steps.listening import Listening
from kohakuterrarium.computer.steps.reading import (
    NotPlainError,
    NotReadError,
    find_text,
)
from kohakuterrarium.screen.steps import Steps

WAIT_S = 15.0
CHECK_S = 2.0
# a window needs a moment to appear after the click that opens it
WINDOW_MOMENT_S = 0.03
SETTLE_STILL_MS = 250.0
# A script may install, build or render; the user can stop it at any time.
SCRIPT_S = 600.0
OUT_OF_TIME = (
    "the script was ended after {seconds:g} s, its `timeout`; "
    "what it opened with a window stays open"
)
WAITS = (
    "the script waits for a program it opened and goes on when that is closed; one "
    "opened beside it (`open`, `setsid`, `Start-Process`) is not waited for"
)
# A window that has just come is often still empty.
OPENED_STILL_MS = 400.0
OPENED_S = 5.0
SETTLE_S = 1.5
# A recording that is shorter than asked for by more than this is told.
SHORT_S = 0.1
# Steps after which the screen is as the creature asked for it.
WATCHES = frozenset({"wait", "check", "picture", "open", "listen"})
REPEAT_TIMES = 100
# The plus between two keys that are pressed together, with what spaces it has.
JOINED = re.compile(r"(?<=[^\s+])\s*\+\s*(?=\S)")

# Called before each step; raises ``StepStopped`` when the list must not go on.
Gate = Callable[[], None]


class StepStopped(Exception):
    """The list ends here; the text says why."""


class NotThere(StepStopped):
    """What a step needs did not come; the step did nothing."""


@dataclass
class StepReport:
    """What came of a list of steps."""

    done: int = 0
    stopped_at: str = ""
    stopped: str = ""
    notes: list[str] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    closed: list[str] = field(default_factory=list)
    pictures: list[tuple[str, bytes, Region | None]] = field(default_factory=list)
    # what was recorded, each with its step
    sounds: list[tuple[str, Heard]] = field(default_factory=list)
    seconds: float = 0.0


class StepRun:
    """One list on one screen.

    ``on_new_window`` is ``stop`` or ``go``: whether a window that opens, and that
    the next step does not wait for, ends the list.
    """

    def __init__(
        self,
        screen: Screen,
        *,
        on_new_window: str,
        gate: Gate,
        tell: Tell = NOBODY,
        shown: Steps | None = None,
    ) -> None:
        self._screen = screen
        self._doer = Doer(screen, tell, gate)
        self._judge = Judge(screen)
        self._listening = Listening(screen)
        self._stops_at_windows = on_new_window == STOP
        self._gate = gate
        self._shown = shown or Steps()
        self._known: dict[str, str] = {}
        self._remembers = False
        # steps of which a note was kept
        self._noted: set[int] = set()
        self._before_first: Callable[[dict[str, Any]], Awaitable[None]] | None = None
        self.report = StepReport()

    async def go(
        self,
        steps: list[dict[str, Any]],
        before_first: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> StepReport:
        """Do ``steps``; ``before_first`` may refuse the first that acts on the screen."""
        report, started = self.report, time.monotonic()
        self._remembers = _uses(steps, "changed")
        self._before_first = before_first
        first = await self._windows()
        self._known = dict(first)
        try:
            await self._steps(steps, "")
            await self._listening.wait(self._gate)
        except StepStopped as exc:
            report.stopped = str(exc)
        except ScreenLostError:
            await self._listening.drop()
            raise
        except ScreenError as exc:
            report.stopped = str(exc)
        except asyncio.CancelledError:
            await asyncio.shield(self._let_all_go())
            raise
        if report.stopped:
            await self._screen.let_go()
        await self._take_sounds()
        if not (report.stopped or report.sounds) and _ends_with_picture(steps):
            # the look after the list is that picture
            report.pictures.pop()
        if report.stopped or steps[-1]["do"] not in WATCHES:
            await self._judge.wait_for({"still": SETTLE_STILL_MS}, SETTLE_S)
        last = await self._windows()
        report.opened = [title for key, title in last.items() if key not in first]
        report.closed = [title for key, title in first.items() if key not in last]
        report.notes += [
            f"waited {seconds:.0f} s, as the user was working in {title}"
            for title, seconds in self._doer.waited.items()
        ]
        report.seconds = time.monotonic() - started
        return report

    async def _let_all_go(self) -> None:
        try:
            await self._screen.let_go()
        finally:
            await self._listening.drop()

    async def _take_sounds(self) -> None:
        """Keep what was recorded; what a list that stopped began is given as far as it
        came."""
        for where, asked, heard in await self._listening.end():
            self.report.sounds.append((where, heard))
            short = asked - heard.seconds > SHORT_S
            self.report.notes.append(
                f"{where} listen: {heard.seconds:.1f} s recorded"
                + (f" of {asked:g}" if short else "")
            )

    async def _steps(self, steps: list[dict[str, Any]], path: str) -> None:
        for index, step in enumerate(steps):
            where = f"{path}{index + 1}"
            self.report.stopped_at = where
            self._gate()
            if "steps" not in step:
                self._shown.begin(**_told(step))
            if KINDS[step["do"]].acts:
                await self._ask_first(step)
                if self._remembers and "steps" not in step:
                    await self._judge.remember()
            await self._one(step, where)
            if "steps" not in step:
                self.report.done += 1
            following = steps[index + 1] if index + 1 < len(steps) else None
            await self._look_for_windows(step, where, following)
        if not path:
            self.report.stopped_at = ""

    async def _ask_first(self, step: dict[str, Any]) -> None:
        if self._before_first is not None and "steps" not in step:
            ask, self._before_first = self._before_first, None
            await ask(step)

    async def _one(self, step: dict[str, Any], where: str) -> None:
        match step["do"]:
            case "wait" if "until" not in step:
                await asyncio.sleep(step["ms"] / 1000)
            case "wait":
                seconds = step.get("timeout", WAIT_S)
                holds, seen = await self._judge.wait_for(
                    step["until"], seconds, self._gate
                )
                if not holds:
                    raise NotThere(f"waited {seconds:g} s in vain; {seen}")
            case "check":
                seconds = step.get("timeout", CHECK_S)
                holds, seen = await self._judge.wait_for(
                    step["that"], seconds, self._gate
                )
                if not holds:
                    raise NotThere(f"the check does not hold; {seen}")
            case "hold":
                await self._doer.perform({"do": "keys_down", "keys": step["keys"]})
                await self._steps(step["steps"], f"{where}.")
                await self._doer.perform({"do": "keys_up", "keys": step["keys"]})
            case "repeat":
                await self._repeat(step, where)
            case "picture":
                region = step.get("region")
                png = await self._screen.picture(region)
                self.report.pictures.append((where, png, region))
            case "listen":
                await self._listening.begin(where, step["seconds"])
            case "click" if "text" in step:
                await self._screen.perform(await self._at_text(step))
            case "run":
                step = {"timeout": SCRIPT_S, **step}
                said = await self._doer.perform(step) or {}
                self._note_script(said, where, step["timeout"])
            case "open":
                said = await self._doer.perform(step) or {}
                self.report.notes.append(f"{where} open: {said.get('text', '')}")
                await self._judge.wait_for({"still": OPENED_STILL_MS}, OPENED_S)
            case "key" if len(row := combinations(step["keys"])) > 1:
                await self._press_row(step, row, where)
            case "type" | "key":
                await self._perform_and_note(step, step, where)
            case _:
                await self._doer.perform(step)

    async def _press_row(
        self, step: dict[str, Any], row: list[str], where: str
    ) -> None:
        """Press one combination after the other, as if each were a step."""
        row = row * step.get("count", 1)
        one = {field: value for field, value in step.items() if field != "count"}
        for number, keys in enumerate(row, 1):
            self._gate()
            await self._perform_and_note({**one, "keys": keys}, step, where)
            if number == len(row):
                return
            try:
                await self._look_for_windows(step, where, step)
            except StepStopped as exc:
                raise StepStopped(f"after key {number} of {len(row)}, {exc}") from None

    async def _perform_and_note(
        self, action: dict[str, Any], step: dict[str, Any], where: str
    ) -> None:
        if said := await self._doer.perform(action):
            self._note_once(step, f"{where} {step['do']}: {said['text']}")

    async def _at_text(self, step: dict[str, Any]) -> dict[str, Any]:
        """The click with the point where its text stands."""
        seconds = step.get("timeout") or CHECK_S
        try:
            x, y = await find_text(self._screen, step, seconds, self._gate)
        except NotReadError as exc:
            raise NotThere(str(exc)) from None
        except NotPlainError as exc:
            raise StepStopped(str(exc)) from None
        plain = {field: value for field, value in step.items() if field not in READ}
        return {**plain, "x": x, "y": y}

    async def _repeat(self, step: dict[str, Any], where: str) -> None:
        times, until = step.get("times", REPEAT_TIMES), step.get("until")
        rounds, seen = 0, ""
        for rounds in range(1, times + 1):
            ended = rounds
            try:
                await self._steps(step["steps"], f"{where}.{rounds}.")
            except NotThere:
                # a screen may reach the end only after the last look at it
                first = self.report.stopped_at == f"{where}.{rounds}.1"
                if until is None or rounds == 1 or not first:
                    raise
                if not (await self._judge.ends(until))[0]:
                    raise
                holds, ended = True, rounds - 1
            else:
                if until is None:
                    continue
                holds, seen = await self._judge.ends(until)
            if holds:
                self.report.notes.append(f"{where} repeat: held after round {ended}")
                return
        self.report.stopped_at = where
        if until is not None:
            raise StepStopped(f"still not so after {rounds} rounds; {seen}")
        self.report.notes.append(f"{where} repeat: {rounds} rounds")

    def _note_once(self, step: dict[str, Any], note: str) -> None:
        """Keep the first note of ``step``, which a repeat does again and again."""
        if id(step) not in self._noted:
            self._noted.add(id(step))
            self.report.notes.append(note)

    def _note_script(self, result: dict[str, Any], where: str, seconds: float) -> None:
        text = result.get("text", "")
        if result.get("cut"):
            text = "[start left out]\n" + text
        if result.get("waits"):
            self.report.notes.append(f"{where} run: {WAITS}\n{text}".strip())
            return
        if result.get("exit") is None:
            raise StepStopped(f"{OUT_OF_TIME.format(seconds=seconds)}\n{text}")
        if result["exit"]:
            raise StepStopped(f"the script ended with code {result['exit']}\n{text}")
        self.report.notes.append(f"{where} run: {text or 'done, no output'}")

    async def _look_for_windows(
        self, step: dict[str, Any], where: str, following: dict[str, Any] | None
    ) -> None:
        if not KINDS[step["do"]].acts or "steps" in step or step["do"] == "open":
            # what a wait or check was about, or was opened, is no surprise any more
            self._known.update(await self._windows())
            return
        await asyncio.sleep(WINDOW_MOMENT_S)
        now = await self._windows()
        new = [title for key, title in now.items() if key not in self._known]
        self._known.update(now)
        expected = following is None or following["do"] in ("wait", "check")
        if new and self._stops_at_windows and not expected:
            names = "; ".join(title or "(no title)" for title in new)
            raise StepStopped(f"a new window opened: {names}")

    async def _windows(self) -> dict[str, str]:
        listed: list[Window] = await self._screen.windows()
        return {window.id: window.title for window in listed}


def combinations(keys: str) -> list[str]:
    """``ctrl+a delete`` as the combinations to press one after the other."""
    return JOINED.sub("+", keys).split() or [keys]


def _ends_with_picture(steps: list[dict[str, Any]]) -> bool:
    return steps[-1]["do"] == "picture" and not steps[-1].get("region")


def _uses(steps: list[dict[str, Any]], condition: str) -> bool:
    for step in steps:
        for name in ("until", "that"):
            if condition in step.get(name, {}):
                return True
        if _uses(step.get("steps", []), condition):
            return True
    return False


def _first_line(code: str) -> str:
    """The first line of a script that does something."""
    lines = (line.strip() for line in code.splitlines())
    return next((line for line in lines if line and not line.startswith("#")), "")


def _told(step: dict[str, Any]) -> dict[str, Any]:
    """The step for the user who watches; of what is typed only the length."""
    match step["do"]:
        case "type":
            return {"kind": "type", "length": len(step["text"])}
        case "key":
            # single characters may be typed text too
            plain = any(len(keys) == 1 for keys in combinations(step["keys"]))
            return {"kind": "key", "target": "" if plain else step["keys"]}
        case "run":
            return {"kind": "run", "target": _first_line(step["code"])}
        case kind:
            return {"kind": kind, "target": step.get("text", "")}
