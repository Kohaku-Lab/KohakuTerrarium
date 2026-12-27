"""The shell lines a user runs from a terminal elsewhere, in the working folder of a creature
and on its machine.

A line is started and asked for by the id its client gave it, so that a client whose
connection was gone goes on where it was, and one that asks a second time starts nothing.
The two requests of a client may overtake each other: a stop waits for its line.
"""

import asyncio
import platform
import time
from dataclasses import dataclass, field
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.builtins.tools.subprocess.user_line import UserLine
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.studio.node.at_place.streams import user_line
from kohakuterrarium.studio.node.attach.pty.router import session_cwd
from kohakuterrarium.studio.node.attach.running import lines
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import current_limits

# How long an answer waits for something new.
WAIT_SECONDS = 5.0
# A line that nobody asked for so long is ended, and forgotten.
ALONE_SECONDS = 600.0
LOOK_SECONDS = 5.0


@dataclass
class _Held:
    creature_id: str
    line: UserLine
    asked_at: float = field(default_factory=time.monotonic)
    keeping: asyncio.Task | None = None


# By engine and id, when a line that is not known was stopped.
_stopped: WeakKeyDictionary[Any, dict[str, float]] = WeakKeyDictionary()


def _held(
    service: LocalTerrariumService, creature_id: str, line_id: str
) -> _Held | None:
    held = lines.get(service.engine, {}).get(line_id)
    if held is None or held.creature_id != creature_id:
        return None
    held.asked_at = time.monotonic()
    return held


async def _keep(engine: Any, line_id: str, held: _Held) -> None:
    """Runs a line as long as somebody asks for it and its creature is there."""
    running = asyncio.create_task(held.line.run())
    try:
        while time.monotonic() - held.asked_at < ALONE_SECONDS:
            await asyncio.sleep(LOOK_SECONDS)
            engine.get_creature(held.creature_id)
    except KeyError:
        pass
    finally:
        running.cancel()
        lines.get(engine, {}).pop(line_id, None)
        await asyncio.wait({running})


@node_op("attach.run_line")
async def run_line(
    service: LocalTerrariumService, *, creature_id: str, line_id: str, line: str
) -> dict[str, Any]:
    """Start a line, once for each ``line_id``; where it runs.

    A caller with limits gets none, as a shell reaches every folder.
    """
    if current_limits() is not None:
        raise PermissionError("Your account is limited and has no terminal.")
    creature = service.engine.get_creature(creature_id)
    hands = hands_of(creature.agent)
    folder = session_cwd(creature) if hands is None else hands.folder
    if _held(service, creature_id, line_id) is None:
        held = _Held(creature_id, user_line(creature.agent, line, folder, apart=True))
        lines.setdefault(service.engine, {})[line_id] = held
        if _stopped.get(service.engine, {}).pop(line_id, None) is not None:
            held.line.stop()
        held.keeping = asyncio.create_task(_keep(service.engine, line_id, held))
    machine = platform.node() if hands is None else hands.place.label
    return {"machine": machine, "folder": folder}


@node_op("attach.read_line")
async def read_line(
    service: LocalTerrariumService, *, creature_id: str, line_id: str, after: int
) -> dict[str, Any] | None:
    """What a line wrote from character ``after`` on and whether it runs, as soon as there
    is something new; None for one that is not known (any more)."""
    held = _held(service, creature_id, line_id)
    return None if held is None else await held.line.news(after, WAIT_SECONDS)


@node_op("attach.stop_line")
async def stop_line(
    service: LocalTerrariumService, *, creature_id: str, line_id: str
) -> bool:
    """End a line and what it started; False for one that is not known, which is not
    started when it comes."""
    held = _held(service, creature_id, line_id)
    if held is not None:
        held.line.stop()
        return True
    now, stopped = time.monotonic(), _stopped.setdefault(service.engine, {})
    for old in [key for key, at in stopped.items() if now - at > ALONE_SECONDS]:
        del stopped[old]
    stopped[line_id] = now
    return False
