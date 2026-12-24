"""Changes of a session as a whole, and of the turn a creature is in."""

from typing import Any

from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.change.arguments import text_of
from kohakuterrarium.studio.manage.targets import Target
from kohakuterrarium.studio.sessions import lifecycle


async def interrupt(
    service: Any, reach: Reach, target: Target, args: dict[str, Any]
) -> str:
    await service.interrupt(target.creature.creature_id, by_user=False)
    return f"{target.creature.name} has stopped its turn and can be written to."


async def stop(service: Any, reach: Reach, target: Target, args: dict[str, Any]) -> str:
    waiting = await lifecycle.stop_session(service, target.session_id)
    if waiting:
        return _later(target, waiting, "stops")
    return f"{target.name} is saved and no longer runs. A message brings it back."


async def end(service: Any, reach: Reach, target: Target, args: dict[str, Any]) -> str:
    waiting = await lifecycle.end_session(service, target.session_id)
    if waiting:
        return _later(target, waiting, "ends")
    return f"{target.name} is finished and stays in the history."


def _later(target: Target, waiting: list[dict[str, str]], what: str) -> str:
    machines = " and ".join(sorted({one["machine"] for one in waiting}))
    return (
        f"{target.name} {what} on {machines} once that is back; it is away now. "
        "Whatever of it is on other machines has stopped."
    )


async def rename(
    service: Any, reach: Reach, target: Target, args: dict[str, Any]
) -> str:
    session = await lifecycle.rename_session(
        service, target.session_id, text_of(args, "name")
    )
    return f'{target.name} is now called "{session.name}".'


async def model(
    service: Any, reach: Reach, target: Target, args: dict[str, Any]
) -> str:
    name = text_of(args, "model")
    await service.switch_model(target.creature.creature_id, name)
    return f"{target.creature.name} now uses {name}."


ACTIONS = {
    "interrupt": interrupt,
    "stop": stop,
    "end": end,
    "rename": rename,
    "model": model,
}

__all__ = ["ACTIONS"]
