"""Copies between the accounts of a server (``/give``): this session for somebody else, and
the word that somebody gave the user one.
"""

from typing import TYPE_CHECKING

from kohakutui.ui import Picker

from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.notices import UNTIL_REPLACED, tell_about
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

GIVEN = "given"
# A long session takes a while to copy.
COPY_SECONDS = 300
TO = "Give a copy of this session to · its files and your keys stay with you"
OUTSIDE = "also goes along, from outside the folder: {names}"
KINDS = {
    "session": "{name} gave you a copy of the session “{title}” · /resume opens it",
    "pearl": "{name} gave you a copy of the Pearl “{title}” · /pearls shows it",
}


async def give(shell: "KtuiShell", name: str) -> None:
    """Copy the session for the account ``name`` of the server; without a name, ask."""
    session: RemoteSession = shell.engine.session
    try:
        people = (await session.get("/api/given/people"))["people"]
        if not people:
            shell.app.notify(say("there is nobody else on this server"), "info", 6)
            return
        wanted = name.casefold()
        to = next((one for one in people if one.casefold() == wanted), None)
        if name and to is None:
            said = say("no account named {name} on this server", name=name)
            shell.app.notify(said, "error")
            return
        saved = (await session.opened()).get("saved_name") or session.session_id
        path = f"/api/sessions/{named(saved)}/give"
        outside = (await session.get(path, timeout=COPY_SECONDS))["outside"]
        also = outside and say(OUTSIDE, names=", ".join(outside))
        if to is None:
            if (to := await _chosen(shell, people, also or None)) is None:
                return
        elif also:
            shell.focused.view.render("notice", f"! {also}", "attention", None)
        made = await session.post(path, {"to": to}, COPY_SECONDS)
    except RemoteError as exc:
        why = one_line(exc.detail, 120)
        shell.app.notify(say("not given: {why}", why=why), "error", 8)
        return
    said = [say("{name} has a copy now", name=made["to"])]
    if left := made["left"] + made["pictures"]:
        said.append(say("without: {parts}", parts=", ".join(left)))
    if made["away"]:
        said.append(say("without the pictures on {machine}", machine=made["away"]))
    shell.app.notify(" · ".join(said), "success", 8)


async def _chosen(
    shell: "KtuiShell", people: list[str], also: str | None
) -> str | None:
    items = [{"label": one, "value": one, "detail": also} for one in people]
    return await shell.panel(Picker(items=items, title=say(TO), max_visible=10))


async def tell_given(shell: "KtuiShell", session: "RemoteSession") -> None:
    """Say what the user was given and has not been told of; it is then known as told."""
    given = (await session.get("/api/given"))["given"]
    new = [one for one in given if not one["seen"]]
    if not new:
        return
    last = new[0]
    said = say(KINDS[last["kind"]], name=last["by"], title=one_line(last["title"], 50))
    if len(new) > 1:
        said += f" · +{len(new) - 1}"
    tell_about(shell.app, GIVEN, said, "info", UNTIL_REPLACED)
    await session.post("/api/given/seen", {"ids": [one["id"] for one in new]})


__all__ = ["give", "tell_given"]
