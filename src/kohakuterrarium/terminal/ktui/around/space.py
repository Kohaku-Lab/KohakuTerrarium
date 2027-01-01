"""What saved sessions take on the disk, and which files of them may go (``/space``)."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.terminal.ktui.around.gems.telling import when
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import size_text
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.deferred import deferred

manage_deleted = deferred("kohakuterrarium.terminal.ktui.around.saved:manage_deleted")
Deleted = deferred("kohakuterrarium.terminal.ktui.start.deleted:Deleted")

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

SESSIONS = "/api/sessions"
PARTS = (
    ("Session data", "session_bytes"),
    ("Old files", "old_bytes"),
    ("Search indexes", "search_bytes"),
    ("Generated media", "artifacts_bytes"),
)
LEFT_ASK = "Delete all of it ({what})? It cannot be brought back."
OLD_ASK = (
    "Delete the old files of all sessions in this list? KT 2.x can then no longer open "
    "these sessions. The sessions themselves stay."
)
MAYBE = "Another session may still show some of them."
ALL = "all"


async def show_space(shell: "KtuiShell") -> None:
    """The figures; a key opens a list of files that may go."""
    kt = shell.kt
    try:
        while True:
            disk = await kt.get(f"{SESSIONS}/disk-usage")
            left = await kt.get(f"{SESSIONS}/left-files")
            old = await kt.get(f"{SESSIONS}/old-files")
            keys = {}
            if left["items"]:
                keys["d"] = "files of deleted sessions"
            if old["items"]:
                keys["o"] = "old files of upgraded sessions"
            keys["b"] = "more on the page"
            if gone := await Deleted(await kt.url()).rows():
                keys["r"] = "sessions deleted lately"
            text = _figures(disk, left, old, gone)
            match await read(shell, say("Disk space used"), text, keys):
                case "d":
                    ask = say(LEFT_ASK, what=_amount(left))
                    if any(item["maybe_shown"] for item in left["items"]):
                        ask += f" {say(MAYBE)}"
                    await _delete(shell, "left-files", "Files of deleted sessions", ask)
                case "o":
                    title = "Old files of upgraded sessions"
                    await _delete(shell, "old-files", title, say(OLD_ASK))
                case "r":
                    await manage_deleted(shell)
                case "b":
                    await kt.open_page("settings/storage")
                    return
                case _:
                    return
    except RemoteError as exc:
        kt.refused(exc)


def _figures(
    disk: dict[str, Any],
    left: dict[str, Any],
    old: dict[str, Any],
    gone: list[dict[str, Any]],
) -> str:
    count = many(disk["count"], "1 session", "{n} sessions")
    lines = [
        f"**{say('Saved sessions')}**: {count}, {size_text(disk['total_bytes'])}",
        "",
    ]
    lines += [
        f"- {say(name)}: {size_text(disk[part])}" for name, part in PARTS if disk[part]
    ]
    none = say("There are none")
    lines += ["", f"**{say('Files of deleted sessions')}**: "]
    lines[-1] += _amount(left) if left["items"] else none
    if old["items"]:
        some = many(len(old["items"]), "1 session", "{n} sessions")
        row = f"**{say('Old files of upgraded sessions')}**: {some}"
        lines += ["", f"{row}, {size_text(old['bytes'])}"]
    if gone:
        some = many(len(gone), "1 session", "{n} sessions")
        size = size_text(sum(row["bytes"] for row in gone))
        lines += ["", f"**{say('Recently deleted')}**: {some}, {size}"]
    lines += ["", f"`{disk['session_dir']}`"]
    return "\n".join(lines)


def _amount(files: dict[str, Any]) -> str:
    return f"{many(files['files'], '1 file', '{n} files')}, {size_text(files['bytes'])}"


async def _delete(shell: "KtuiShell", what: str, title: str, ask: str) -> None:
    """The files that may go, each with its session; one or all are deleted."""
    kt, at = shell.kt, f"{SESSIONS}/{what}"
    while items := (await kt.get(at))["items"]:
        rows = [{"label": say("Delete all"), "value": ALL}]
        rows += [
            {"label": _called(item), "detail": _about(item), "value": item["id"]}
            for item in items
        ]
        picked = await shell.panel(Picker(items=rows, title=say(title), max_visible=12))
        if not picked:
            return
        chosen = [str(picked)]
        if picked == ALL:
            if not await shell.panel(Confirm(question=ask)):
                continue
            chosen = [item["id"] for item in items]
        after = await kt.post(f"{at}/delete", {"ids": chosen})
        if after["kept"]:
            kept = "Some files could not be deleted. A program may be using them."
            shell.app.notify(say(kept), "warning", ttl=8)


def _called(item: dict[str, Any]) -> str:
    """The title of its session, else its creature or its name."""
    return item.get("title") or item.get("creature") or item["name"]


def _about(item: dict[str, Any]) -> str:
    said = [size_text(item["bytes"])]
    if changed := item.get("last_changed"):
        said.append(when(changed))
    elif used := item.get("last_active"):
        said.append(when(datetime.fromisoformat(used).timestamp()))
    if item.get("maybe_shown"):
        said.append(say(MAYBE))
    return " · ".join(said)


__all__ = ["show_space"]
