"""The machines whose creatures work with those of this KT (``/machines``): how each
stands, to part from one and take it back, and the command that brings another one."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.terminal.ktui.around.afar import (
    add_from_afar,
    lines_of,
    offer_new_code,
    paired_names,
    side_of,
    ways_of,
)
from kohakuterrarium.terminal.ktui.around.by_ssh import (
    SSH,
    add_by_ssh,
    lines_of_servers,
    remove_server,
    servers_of,
    ways_of_servers,
)
from kohakuterrarium.terminal.ktui.around.gems.telling import when
from kohakuterrarium.terminal.ktui.around.moving import offer_server
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

JOINING = "/api/lab/joining"
CLIENTS = "/api/lab/clients"
CLOSED = "closed"
ABOUT = (
    "Creatures on other computers show here and work together with the ones on this "
    "computer."
)
NONE = "No other machine is connected."
HOW = (
    "Copy one line and paste it into the terminal of that computer. The pass code is "
    "already in it. KT has to be installed there."
)
THERE = "A creature is started on another machine on the page Graph: Add a creature."
NOT_ENCRYPTED = (
    "Not encrypted: people in the same network may be able to see the content."
)


# what can be done with a machine: the words for it, what follows, what is said then
PART = (
    "Disconnect {machine}",
    "its creatures go on there; it stays off until you connect it again",
    "Disconnected {machine}",
)
PART_OLDER = (PART[0], "older: it connects again by itself after a moment", PART[2])
AGAIN = (
    "Connect {machine} again",
    "within a few seconds if KT runs there",
    "{machine} connects again within a few seconds if KT runs there",
)
TAKE_OFF = (
    "Take {machine} off this list",
    "until it connects again; its sessions stay",
    "{machine} is off the list",
)
TAKE_OFF_PARTED = (
    TAKE_OFF[0],
    "its sessions stay; after this only that computer can connect it again",
    TAKE_OFF[2],
)


# why others cannot join though they may
REASONS = {
    "port_in_use": "Not open: another program uses port {port}. Choose another on the page.",
    "port_refused": "Not open: the system does not give port {port} to KT. Choose another on "
    "the page.",
    "address_not_here": "Not open: {own_address} is no address of this computer now.",
    "no_network": "Not open: this computer is in no network. KT opens it by itself once "
    "there is one.",
    "failed": "Not open: {detail}. KT also tries again by itself.",
}


ALONE = (
    "This session runs in this terminal, so its creatures all work on this computer. "
    "In the KT server it can have some on others."
)
MOVE = (
    "In the KT server a session can have creatures on other machines. Let this one go on "
    "there?"
)


async def show_machines(shell: "KtuiShell") -> None:
    """How the machines stand, until it is closed or one is added."""
    kt = shell.kt
    try:
        while True:
            status, joining = await kt.get("/api/lab/status"), await _joining(shell)
            afar, keys = await side_of(shell), {}
            servers = await servers_of(shell)
            adds = {
                "Add a server over SSH": servers is not None,
                "Add one from this network": bool(joining),
                "Add one from another network": bool(afar),
            }
            if any(adds.values()):
                keys["a"] = "add a machine"
            if joining and joining["state"] != CLOSED and not joining["given"]:
                keys["c"] = "let no other join"
            if shell.kt.session is None:
                keys["s"] = "go on in the KT server"
            if ways := [
                *(_ways(status, paired_names(afar)) if joining else ()),
                *ways_of(afar, [one["pairing"] for one in servers or ()]),
                *ways_of_servers(servers or []),
            ]:
                keys["m"] = "change one"
            keys["b"] = "more on the page"
            text = _standing(status, joining, kt.session is None, paired_names(afar))
            text = "\n".join((text, *lines_of_servers(servers or []), *lines_of(afar)))
            match await read(shell, say("Machines"), text, keys):
                case "a":
                    match await _way_to_add(
                        [way for way, can in adds.items() if can], shell
                    ):
                        case "Add a server over SSH":
                            await add_by_ssh(shell, servers or [])
                        case "Add one from this network":
                            await _add(shell, joining)
                        case "Add one from another network":
                            await add_from_afar(shell)
                case "c":
                    await kt.put(JOINING, {"on": False})
                case "m":
                    await _change(shell, ways)
                case "s":
                    await offer_server(shell, say("Machines"), MOVE, "/machines")
                    return
                case "b":
                    await kt.open_page("settings/sites")
                    return
                case _:
                    return
    except RemoteError as exc:
        kt.refused(exc)


async def _way_to_add(ways: list[str], shell: "KtuiShell") -> str | None:
    """The one of ``ways`` that is chosen; the only one without a question."""
    if len(ways) == 1:
        return ways[0]
    items = [{"label": say(way), "value": way} for way in ways]
    return await shell.panel(Picker(items=items, title=say("Add a machine")))


async def _joining(shell: "KtuiShell") -> dict[str, Any]:
    """Whether others may join; nothing for an account that has no say in it."""
    try:
        return await shell.kt.get(JOINING)
    except RemoteError as exc:
        if exc.status not in (401, 403):
            raise
        return {}


def _standing(
    status: dict[str, Any], joining: dict[str, Any], alone: bool, paired: list[str]
) -> str:
    """``alone``: this session runs in ktui itself."""
    lines = [say(ABOUT), ""]
    for one in status["clients"]:
        said = [say("connected"), f"KT {one['kt_version']}"]
        if not one["private"]:
            said.append(say(NOT_ENCRYPTED))
        lines.append(f"- **{literal(one['node_id'])}**: {' · '.join(said)}")
    parted = {one["node_id"]: one["at"] for one in status["disconnected"]}
    away = [one for one in status["away"] if one["node_id"] not in status["unlisted"]]
    known = {one["node_id"] for one in status["away"]} | {*status["unlisted"]}
    away += [{"node_id": name, "sessions": []} for name in parted if name not in known]
    for one in away:
        said = (
            [say("away since {time}", time=when(one["last_seen"]))]
            if (one["node_id"] not in parted)
            else [say("disconnected since {time}", time=when(parted[one["node_id"]]))]
        )
        if n := len(one["sessions"]):
            said.append(many(n, "1 session waits", "{n} sessions wait"))
        lines.append(f"- **{literal(one['node_id'])}**: {' · '.join(said)}")
    told = {one["node_id"] for one in (*status["clients"], *away, *status["newer"])}
    lines += [
        f"- **{literal(name)}**: {say('away')}" for name in paired if name not in told
    ]
    newer = (
        "Has a newer KohakuTerrarium. Update the one here, then start it there again."
    )
    lines += [
        f"- **{literal(one['node_id'])}**: {say(newer)}" for one in status["newer"]
    ]
    if len(lines) == 2:
        lines.append(say(NONE))
    else:
        lines += ["", say(ALONE if alone else THERE)]
    if joining.get("state") == CLOSED:
        lines += ["", say("Other machines cannot join now.")]
    elif reason := joining.get("reason"):
        lines += ["", _why(joining, reason)]
    elif address := joining.get("address"):
        lines += ["", say("Others join at {address}", address=f"`{address}`")]
    return "\n".join(lines)


def _ways(
    status: dict[str, Any], paired: list[str]
) -> list[tuple[str, str, str, tuple[str, str, str]]]:
    """What can be done now: the method, the path, the machine and the words. One that is
    ``paired`` is not taken off the list but removed for good."""
    found = []
    for one in status["clients"]:
        words, name = PART if one["stays_off"] else PART_OLDER, one["node_id"]
        found.append(("post", f"{_path_of(name)}/disconnect", name, words))
    parted = [one["node_id"] for one in status["disconnected"]]
    found += [
        ("post", f"{_path_of(name)}/connect-again", name, AGAIN)
        for name in parted
        if name not in status["unlisted"]
    ]
    gone = dict.fromkeys([*(one["node_id"] for one in status["away"]), *parted])
    found += [
        (
            "delete",
            _path_of(name),
            name,
            TAKE_OFF_PARTED if name in parted else TAKE_OFF,
        )
        for name in gone
        if name not in status["unlisted"] and name not in paired
    ]
    return found


def _path_of(name: str) -> str:
    return f"{CLIENTS}/{named(name)}"


async def _change(shell: "KtuiShell", ways: list[tuple]) -> None:
    """Lets one of ``ways`` be chosen, each with what follows from it, and does it."""
    items = [
        {
            "label": say(words[0], machine=name),
            "value": str(at),
            "detail": say(words[1]),
        }
        for at, (_method, _path, name, words, *_body) in enumerate(ways)
    ]
    picked = await shell.panel(Picker(items=items, title=say("Machines")))
    if picked is None:
        return
    method, path, name, words, *body = ways[int(picked)]
    if path.startswith(SSH):
        if (answer := await remove_server(shell, path, *body)) is None:
            return
    else:
        answer = await getattr(shell.kt, method)(path, *body)
    shell.app.notify(say(words[2], machine=name), "success")
    if isinstance(answer, dict) and answer.get("knows_code"):
        await offer_new_code(shell, answer["knows_code"])


def _why(joining: dict[str, Any], reason: str) -> str:
    known = {name: joining[name] for name in ("port", "own_address", "detail")}
    return say(REASONS.get(reason, REASONS["failed"]), **known)


async def _add(shell: "KtuiShell", joining: dict[str, Any]) -> None:
    """Lets others join, and gives the line that brings one."""
    kt = shell.kt
    if joining["state"] == CLOSED:
        joining = await kt.put(JOINING, {"on": True})
    if not joining["address"] or joining["reason"]:
        raise RemoteError(_why(joining, joining["reason"] or "no_network"))
    question = say("Name of the machine (empty: the name of that computer)")
    name = await shell.panel(Prompt(question=question))
    if name is None:
        return
    token = (await kt.get(f"{JOINING}/token"))["token"]
    called = "-".join(str(name).split())
    called = f"--name {called} " if called else ""
    line = f'kt client {called}--host "{joining["address"]}" --token={token}'
    text = f"{say(HOW)}\n\n```\n{line}\n```"
    if joining["address"].startswith("ws://") and joining.get("place") != "here":
        text += f"\n\n{say(NOT_ENCRYPTED)}"
    shell.app.copy(line)
    shell.app.notify(say("Command copied"), "success")
    if await read(shell, say("Add a machine"), text, {"y": "copy"}) == "y":
        shell.app.copy(line)


__all__ = ["show_machines"]
