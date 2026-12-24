"""Changes of a session as a whole, and of the turn a creature is in."""

from typing import Any

from kohakuterrarium.studio.manage.change.subject import Action, Subject
from kohakuterrarium.studio.sessions import lifecycle


async def interrupt(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    await service.interrupt(subject.creature_id, by_user=False)
    return f"{subject.creature} has stopped its turn and can be written to."


async def stop(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    waiting = await lifecycle.stop_session(service, subject.session_id)
    if waiting:
        return _later(subject, waiting, "stops")
    return f"{subject.session} is saved and no longer runs. A message brings it back."


async def end(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    waiting = await lifecycle.end_session(service, subject.session_id)
    if waiting:
        return _later(subject, waiting, "ends")
    return f"{subject.session} is finished and stays in the history."


def _later(subject: Subject, waiting: list[dict[str, str]], what: str) -> str:
    machines = " and ".join(sorted({one["machine"] for one in waiting}))
    return (
        f"{subject.session} {what} on {machines} once that is back; it is away now. "
        "Whatever of it is on other machines has stopped."
    )


async def rename(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    session = await lifecycle.rename_session(service, subject.session_id, args["name"])
    return f'{subject.session} is now called "{session.name}".'


async def model(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    await service.switch_model(subject.creature_id, args["model"])
    return f"{subject.creature} now uses {args['model']}."


ACTIONS: dict[str, Action] = {
    "interrupt": interrupt,
    "stop": stop,
    "end": end,
    "rename": rename,
    "model": model,
}

__all__ = ["ACTIONS"]
