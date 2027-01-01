"""Changes of a session that need none of its creatures: it may run or be saved."""

import asyncio
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.session.machines.holder import HOST_NODE, TEAM_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Outcome, Reach
from kohakuterrarium.studio.manage.catalog import find_folder
from kohakuterrarium.studio.manage.change.arguments import is_on, text_of
from kohakuterrarium.studio.manage.targets import saved_file
from kohakuterrarium.studio.manage.views import (
    SessionView,
    places_elsewhere,
    sessions,
    with_file,
)
from kohakuterrarium.studio.persistence.ended import end_saved
from kohakuterrarium.studio.persistence.projects import mark_sessions
from kohakuterrarium.studio.persistence.teams.teams import parts_of
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)

THIS_COMPUTER = "this computer"


async def of_whole(
    service: Any,
    reach: Reach,
    action: str,
    name: str,
    view: SessionView | None,
    args: dict[str, Any],
) -> Outcome:
    """``end`` a session that is only saved, or ``hide`` or ``move`` any."""
    path = Path(view.path) if view and view.path else await saved_file(reach, name)
    if path is None:
        raise NotFoundError(f"No session is called {name!r}. kt_look shows them all")
    word = view.word if view else normalize_session_stem(path)
    title = view.title if view else await asyncio.to_thread(_title, path)
    did = {"do": action, "session": word, "title": title, "at": word}
    match action:
        case "hide":
            on = is_on(args.get("on"))
            text = await asyncio.to_thread(_hide, reach, path, word, on)
            if on and view is not None:
                text += " It is listed as long as it runs."
            return Outcome(text, did=did | {"on": on})
        case "move":
            machine = named_machine(text_of(args, "machine"))
            folder = text_of(args, "folder", required=False)
            text = await move(service, reach, path, machine, folder)
            return Outcome(text, did=did | {"name": shown_machine(machine)})
    engine = as_engine(service)
    if link.host_of(engine) is not None:
        await link.ask(engine, "end_saved", path=str(path))
    else:
        await asyncio.to_thread(end_saved, path, _finder(path))
    return Outcome(f"{word} is finished and stays in the history.", did=did)


def named_machine(name: str) -> str:
    """The node that a manager calls ``name``."""
    return HOST_NODE if name.casefold() == THIS_COMPUTER else name


def shown_machine(machine: str) -> str:
    return "" if machine == HOST_NODE else machine


async def move(
    service: Any, reach: Reach, path: Path, machine: str, folder: str
) -> str:
    """Have the session of a file run on ``machine``, in ``folder`` when that is given."""
    engine, word = as_engine(service), normalize_session_stem(path)
    where = shown_machine(machine) or THIS_COMPUTER
    if not link.reaches_others(engine):
        raise InvalidRequestError(
            f"There is no machine {where!r} to move to: this KT runs on this computer only"
        )
    views = await sessions(service, sure=True)
    view = with_file(views, path)
    if view is not None and view.is_away:
        away = " and ".join(view.machines)
        raise ConflictError(f"{word} is on {away}, which is away now")
    if await asyncio.to_thread(_is_team, path) or view and _homes(view) > 1:
        raise InvalidRequestError(
            f"The creatures of {word} are on several machines, and each stays on its own"
        )
    if view is not None and view.machines == list(
        filter(None, [shown_machine(machine)])
    ):
        return f"{word} runs on {where} already."
    busy = [] if view is None else [m.name for m in view.members if _works(m.turn)]
    if folder:
        live = places_elsewhere(views)
        folder, _ = await asyncio.to_thread(find_folder, folder, reach, machine, live)
    how = {"path": str(path), "on": machine, "folder": folder}
    try:
        await link.ask(engine, "resume", link.RESUME_SECONDS, **how)
    except ConflictError as exc:
        hint = "" if folder else f". args.folder names one to work in on {where}"
        raise ConflictError(f"{str(exc).rstrip('.')}{hint}") from exc
    now = with_file(await sessions(service, sure=True), path)
    if now is None:
        raise ConflictError(f"{word} was moved to {where}, but does not run there now")
    text = f"{now.word} runs on {where} now, in {now.folder or 'no folder'}."
    if busy:
        text += (
            f" The turn of {' and '.join(busy)} ended with that, and what it asked is "
            f"asked no more: kt_send to {now.word} tells it to go on."
        )
    return text


def _works(turn: dict[str, Any]) -> bool:
    return turn.get("state") in ("running", "waiting")


def _homes(view: SessionView) -> int:
    return len({one.machine for one in view.members})


def _is_team(path: Path) -> bool:
    return len(read_session_meta(path, keys=(TEAM_KEY,)).get(TEAM_KEY) or ()) > 1


def _title(path: Path) -> str:
    return str(read_session_meta(path, keys=("name",)).get("name") or "")


def _finder(path: Path) -> Any:
    return partial(resolve_session_path, session_dir=path.parent, partial=False)


def _hide(reach: Reach, path: Path, word: str, on: bool) -> str:
    names = {word, *(part.name for part in parts_of(path, _finder(path)))}
    mark_sessions(names, {"hidden": on}, user_id=reach.user_id)
    if not on:
        return f"{word} is in the lists again."
    return (
        f"{word} is archived: the lists leave it out, a search still finds it. Back: "
        f"kt_change(action='hide', at={word!r}, args={{\"on\": false}}). Deleting it for "
        "good is the user's: tell them how many you put away and where that is, "
        "[History](/?open=history); kt_point(history.hidden, history.choose) takes them "
        "there."
    )


__all__ = ["move", "named_machine", "of_whole"]
