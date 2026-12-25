"""A saved session that goes on in a running KT, where ktui shows it like ``kt attach``.
Leaving ktui leaves the session running.

``kt resume`` does it for a session that another machine has (``resume_there``) or that
runs in a KT here already (``join_running``), ktui for the one it shows, to let agents
outside KT into it (``go_on_in_server``).
"""

import asyncio
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from kohakuterrarium.cli.missing_pictures import NotRepaired, ask_about
from kohakuterrarium.cli.session_file import called, session_dir
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    ktui_unavailable,
    request_session,
    typed_session,
)
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.lock import FileLock

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.servers import Reached
    from kohakuterrarium.session.resume.images import MissingImagesPolicy
    from kohakuterrarium.studio.persistence.listed.rows import Row

httpx = deferred_module("httpx")
_servers = deferred_module("kohakuterrarium.builtins.ktui.servers")
_reach = deferred_module("kohakuterrarium.studio.persistence.listed.reach")
attach_cli = deferred("kohakuterrarium.terrarium.engine.cli.ktui_remote:attach_cli")
server_for_daemon = deferred("kohakuterrarium.cli.entry.daemon:server_for_daemon")
read_session_meta = deferred(
    "kohakuterrarium.session.readonly.metadata:read_session_meta"
)

_RENDERERS = {"cli": "inline", "plain": "inline", "tui": "fullscreen"}


class _NotResumed(Exception):
    """Why the server did not resume it, said to the user."""


def resume_there(
    row: "Row",
    *,
    pwd: str | None = None,
    llm: str | None = None,
    io_mode: str | None = None,
    missing_images: "MissingImagesPolicy | None" = None,
    by_script: bool = False,
) -> int | None:
    """Resume ``row`` on its machines and show it; the exit code.

    None when no KT runs here and this computer has a part of the team: that part can
    go on without the others. A script (``by_script``) reads why on stderr.
    """
    name, machine = called(row), ", ".join(row.machines)
    found, refused = _servers.reach_servers()
    server = _best(row, found)
    told = sys.stderr if by_script else sys.stdout
    if server is None and row.here is not None:
        alone = "KT is not running here, so only the creatures on this computer go on."
        print(say(alone), file=sys.stderr)
        return None
    if server is None:
        print(_no_server(name, machine, refused), file=told)
    elif row.here is None and (
        away := _reach.out_of_reach(row.machines, server.status)
    ):
        print(_reach.away_words(say, name, away), file=told)
    elif by_script:
        piped = '"{session}" is on {machine}, where you talk to it in a terminal; the input of this command is none.'
        print(say(piped, session=name, machine=machine), file=told)
    elif missing := ktui_unavailable():
        print(missing)
    else:
        return _go_on(server.url, row, name, pwd, llm, io_mode, missing_images)
    print(say("To go on with it on this computer instead:"), file=told)
    print(f"  kt resume {_typed(row.path)} --here", file=told)
    return 1


def join_running(
    path: Path, *, llm: str | None = None, io_mode: str | None = None
) -> int | None:
    """Show the session at ``path`` in the KT of this computer that runs it, as
    ``kt attach`` does; the exit code. None when nobody has it open, or no KT that can be
    asked, or ktui is not here.
    """
    there = None if ktui_unavailable() else where_it_runs(path)
    if there is None:
        return None
    url, session_id = there
    joined = "KT at {url} runs this session already, so it is shown from there."
    print(say(joined, url=url), file=sys.stderr)
    if llm:
        with _servers.ask(url, None) as http:
            refused = use_model(http, session_id, llm)
        if refused:
            print(say("Error: {error}", error=reason(refused)), file=sys.stderr)
    return attach_cli(session_id, url, None, _RENDERERS.get(io_mode or ""))


def where_it_runs(path: Path, *, elsewhere: bool = False) -> tuple[str, str] | None:
    """The address of the KT of this computer that runs the session at ``path``, and the
    id it runs under. ``elsewhere`` is one of another machine, whose file here is free.
    """
    if not elsewhere and not FileLock(f"{path}.lock").is_taken():
        return None
    name = normalize_session_stem(path)
    running = asyncio.run(_servers.running_everywhere())
    there = next((one for one in running if one["saved_name"] == name), None)
    return None if there is None else (there["url"], str(there["session_id"]))


def go_on_in_server(path: str, llm: str | None = None) -> int:
    """Have the server in the background resume the session at ``path``, and show it with
    the agents outside KT; where that fails, ktui goes on with it here and says why."""
    print(say("The session goes on in the KT server…"), file=sys.stderr)
    try:
        url, note = server_for_daemon()
        name = normalize_session_stem(Path(path))
        with _servers.ask(url, None) as http:
            session_id = _resumed(http, name, {}, None)
            if llm and (refused := use_model(http, session_id, llm)):
                print(say("Error: {error}", error=reason(refused)), file=sys.stderr)
    except (_NotResumed, NotRepaired, EOFError, RuntimeError, httpx.HTTPError) as exc:
        why = say("The KT server did not take it: {error}", error=reason(exc))
        print(why, file=sys.stderr)
        request_session(path, why)
        return 1
    if note:
        print(note)
    return attach_cli(session_id, url, invites=True)


def _best(row: "Row", found: "list[Reached]") -> "Reached | None":
    """The KT that has a machine of ``row``, else one that had it, else any for workers."""
    hosts = [one for one in found if one.has_machines]
    for key in ("clients", "away"):
        for one in hosts:
            named = {machine["node_id"] for machine in one.status.get(key) or ()}
            if named.intersection(row.machines):
                return one
    if hosts or row.here is not None:
        return next(iter(hosts), None)
    return next(iter(found), None)


def _no_server(name: str, machine: str, refused: str) -> str:
    if refused:
        why = "KT did not let this command in: {why}. A host token goes into KT_HOST_TOKEN."
        return say(why, why=reason(refused))
    off = '"{session}" is on {machine}, and only a running KT reaches {machine}: start KT here first.'
    return say(off, session=name, machine=machine)


def _typed(path: Path) -> str:
    try:
        title = str(read_session_meta(path, keys=("name",)).get("name") or "")
    except Exception:
        title = ""
    return typed_session(path, session_dir(), title)


def _go_on(
    url: str,
    row: "Row",
    name: str,
    pwd: str | None,
    llm: str | None,
    io_mode: str | None,
    missing_images: "MissingImagesPolicy | None",
) -> int:
    machine = ", ".join(row.machines)
    resuming = 'Resuming "{session}" on {machine}…'
    print(say(resuming, session=name, machine=machine), file=sys.stderr)
    try:
        with _servers.ask(url, None) as http:
            body: dict[str, Any] = {"pwd": _whole(pwd)} if pwd else {}
            if len(row.parts) == 1:
                body["on_node"] = row.machines[0]
            session_id = _resumed(http, row.names[0], body, missing_images)
            if llm and (refused := use_model(http, session_id, llm)):
                print(say("Error: {error}", error=reason(refused)), file=sys.stderr)
    except (NotRepaired, KeyboardInterrupt, EOFError) as exc:
        if isinstance(exc, NotRepaired):
            return exc.code
        print(say("\nInterrupted"))
        return 0
    except (_NotResumed, httpx.HTTPError) as exc:
        print(say("Error: {error}", error=reason(exc)))
        return 1
    return attach_cli(session_id, url, None, _RENDERERS.get(io_mode or ""))


def _resumed(
    http: Any,
    name: str,
    body: dict[str, Any],
    missing_images: "MissingImagesPolicy | None",
) -> str:
    """Have the server resume the session ``name``, asking what it needs; the id it runs
    under."""
    path, asks_folder = (
        f"/api/sessions/{quote(name, safe='')}/resume",
        "pwd" not in body,
    )
    while True:
        answer = http.post(path, json=body)
        if answer.is_success:
            return str(answer.json()["session"]["session_id"])
        detail = _detail(answer)
        match detail.get("code"):
            case "missing_resume_images":
                confirmation = ask_about(detail, missing_images)
                member = detail.get("member_id")
                if member is None:
                    body["image_repair_confirmation"] = confirmation
                else:
                    known = body.setdefault("member_image_repair_confirmations", {})
                    known[member] = confirmation
                    if confirmation is None:
                        del known[member]
            case "workspace_replacement_required" | "unresolved" if asks_folder:
                if not _replace_folders(http, path, body):
                    raise _NotResumed(_servers.refusal(answer))
            case _:
                raise _NotResumed(_servers.refusal(answer))


def _detail(answer: Any) -> dict[str, Any]:
    try:
        detail = answer.json()["detail"]
    except (KeyError, TypeError, ValueError):
        return {}
    return detail if isinstance(detail, dict) else {}


def _replace_folders(http: Any, path: str, body: dict[str, Any]) -> bool:
    """Ask for a folder in place of each one that is gone, and put it into ``body`` for the
    creatures that worked there; False when none is gone."""
    answer = http.post(f"{path}/preflight", json=body)
    if not answer.is_success:
        raise _NotResumed(_servers.refusal(answer))
    checked = answer.json()
    parts = [one for one in checked["members"] if "sid" in one] or [checked]
    gone = [(part, gap) for part in parts for gap in part["gaps"]]
    for part, gap in gone:
        sid, node = part.get("sid"), part.get("on_node") or body.get("on_node")
        folder = _other_folder(str(gap.get("saved_pwd") or ""), node)
        if gap["gap_id"] == "legacy":
            given = body.setdefault("member_pwd_overrides", {}) if sid else body
            given[sid or "pwd"] = folder
            continue
        key = "member_workspace_overrides" if sid else "workspace_overrides"
        given = body.setdefault(key, {})
        given = given.setdefault(sid, {}) if sid else given
        given[gap["gap_id"]] = folder
    return bool(gone)


def _other_folder(saved: str, node: str | None) -> str:
    """The folder on ``node`` to work in, as ``saved`` is gone there."""
    if node in (None, HOST_NODE):
        print(say("The folder of this session is gone: {path}", path=saved))
    elif saved:
        gone = "The working folder is not there on {node}: {named}"
        print(say(gone, node=node, named=saved))
    else:
        print(say("No working folder is known on {node}", node=node))
    if not is_terminal(sys.stdin):
        raise _NotResumed(say("Name another folder of that machine with --pwd."))
    entered = input(say("Go on in which folder? (Enter leaves) ")).strip()
    if not entered:
        print(say("Resume cancelled."))
        raise NotRepaired(0)
    return _whole(entered)


def _whole(folder: str) -> str:
    """The whole path of ``folder``, which may be one of another system: a part of a path
    would be looked for where the KT of that machine was started."""
    kinds = (PurePosixPath, PureWindowsPath)
    if any(kind(folder).is_absolute() for kind in kinds):
        return folder
    return str(Path(folder).resolve())


def use_model(http: Any, session_id: str, model: str) -> str:
    """Give every creature of the running session ``model``; why not, "" when it has it."""
    answer = http.get(f"/api/sessions/active/{session_id}/creatures")
    if not answer.is_success:
        return _servers.refusal(answer)
    for one in answer.json():
        creature = quote(str(one.get("creature_id") or one.get("agent_id")), safe="")
        at = f"/api/sessions/{session_id}/creatures/{creature}/model"
        answer = http.post(at, json={"model": model})
        if not answer.is_success:
            return _servers.refusal(answer)
    return ""


__all__ = [
    "go_on_in_server",
    "join_running",
    "resume_there",
    "use_model",
    "where_it_runs",
]
