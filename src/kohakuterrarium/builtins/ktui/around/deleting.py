"""Deletes saved sessions (``/delete``)."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.builtins.ktui.around.kt import named
from kohakuterrarium.builtins.ktui.format import size_text
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.said_search import SaidSearch
from kohakuterrarium.builtins.ktui.sessions import session_dir
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.machines import HOST_NODE

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

SECONDS = 120
KEEP_FILES, WITH_FILES = "keep", "with"


async def delete_sessions(shell: "KtuiShell") -> None:
    """The saved sessions but this one; each that is chosen is deleted after a question."""
    while True:

        def changed() -> None:
            shell.palette.relist([*search.entries, *search.last_row])

        search = SaidSearch(session_dir(), changed)
        hint = say("words from a session · enter deletes it, after a question")
        loading = say("reading the saved sessions…")
        others = shell.sessions.others
        if not (picked := await shell.palette.pick(hint, loading, others, search)):
            return
        title = next((r.name for r in search.rows if r.action == picked), "")
        name = normalize_session_stem(Path(picked))
        try:
            await _delete(shell, name, title or name)
        except RemoteError as exc:
            shell.kt.refused(exc)
            return


async def _delete(shell: "KtuiShell", name: str, title: str) -> None:
    kt, at = shell.kt, f"/api/sessions/{named(name)}"
    about = await kt.get(f"{at}/deletion", team=True)
    shared, away = about["shown_elsewhere"], about["node_away"]
    offers = [{"value": KEEP_FILES, "label": say("Delete")}]
    if away and not shared and not about["files"]:
        more = say(
            "Also delete the pictures, videos and other files it may have on {machine}",
            machine=about["node"],
        )
        offers.append({"value": WITH_FILES, "label": more})
    elif files := _files(about):
        offers[0]["detail"] = say("its files stay on the disk")
        offers.append({"value": WITH_FILES, "label": files})
    question = " ".join([say('Delete the session "{name}"?', name=title), *_too(about)])
    chosen = await shell.panel(Picker(items=offers, title=question))
    if not chosen:
        return
    with_files = str(chosen == WITH_FILES).lower()
    at = f"{at}?team=true&artifacts={with_files}"
    done = await kt.delete(at, SECONDS)
    shell.app.notify(_outcome(done), "success")


def _files(about: dict[str, Any]) -> str:
    """What the wider choice deletes besides the session; "" when there is nothing."""
    files = 0 if about["shown_elsewhere"] else about["files"]
    size, desks = size_text(about["bytes"]), about["desks"]
    if files and desks:
        said = (
            "Also delete its pictures, videos and other files ({n}, {size}) and its "
            "creatures' desktops ({desks})"
        )
        return say(said, n=files, size=size, desks=desks)
    if files:
        said = "Also delete its pictures, videos and other files ({n}, {size})"
        return say(said, n=files, size=size)
    return say("Also delete its creatures' desktops ({n})", n=desks) if desks else ""


def _too(about: dict[str, Any]) -> list[str]:
    """What else the deletion concerns, one sentence each."""
    said = []
    if about["shown_elsewhere"] and about["files"]:
        shared = (
            "Another session may show its pictures and videos, so these files stay on "
            "the disk."
        )
        said.append(say(shared))
    if pearls := about["pearls"]:
        goes = "Its Pearls go with it ({n}). A fork keeps its own."
        said.append(say(goes, n=pearls))
    if now := about.get("nodes_now"):
        machines = ", ".join(
            say("the server") if one == HOST_NODE else one for one in now
        )
        said.append(say("The part on {machines} is deleted now.", machines=machines))
    if machine := about["node"]:
        copy = (
            "{machine} is away: the copy there is deleted once it is back."
            if about["node_away"]
            else "The copy on {machine} is deleted too."
        )
        said.append(say(copy, machine=machine))
    return said


def _outcome(done: dict[str, Any]) -> str:
    said = "Session deleted"
    if done.get("artifacts") == "kept":
        said = "Session deleted; its files stay on the disk"
    if done.get("desks_left"):
        said = (
            "Session deleted; a desktop could not be deleted and stays in the settings"
        )
    parts = [say(said)]
    if done.get("node_waits"):
        waits = "The copy on {machine} is deleted the next time it connects"
        parts.append(say(waits, machine=done["node"]))
    return " · ".join(parts)


__all__ = ["delete_sessions"]
