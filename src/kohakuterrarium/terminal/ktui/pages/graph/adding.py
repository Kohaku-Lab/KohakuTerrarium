"""Adding a creature to the focused graph: on which machine, which one, its name, and where
it works on another machine."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.llm.profiles.resolve import choose_login_of
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.catalog.packages.scan import scan_catalog
from kohakuterrarium.studio.sessions.module_defaults import asking_first
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import other_languages, system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

BY_PATH = "path:"


@dataclass(frozen=True)
class Wanted:
    config: str
    # None: as its config is called
    name: str | None
    # another machine than that of the session, and the folder there; empty for its own
    machine: str = ""
    folder: str = ""
    # empty: that of its config
    llm: str = ""


async def ask(shell: "KtuiShell") -> Wanted | None:
    """What the user wants to add; None when they left a question."""
    adding = getattr(shell.engine, "adding", None)
    if (place := await ask_machine(shell, adding)) is None:
        return None
    home, machine = place
    config = await _pick_config(shell, adding, machine or home)
    if not config:
        return None
    question = Prompt(question=say("Name (empty: the config's)"), placeholder="")
    name = await shell.panel(question)
    if name is None:
        return None
    name = str(name).strip() or None
    if machine in ("", home):
        return Wanted(config, name)
    folder = await ask_folder(shell, adding, machine)
    return Wanted(config, name, machine, folder) if folder else None


async def start(shell: "KtuiShell", wanted: Wanted, graph_id: str, channel: str) -> str:
    """Adds it; its name. ``channel`` is how one of another machine joins."""
    adding = getattr(shell.engine, "adding", None)
    if adding is None:
        if wanted.llm:
            choose_login_of(wanted.llm)
        creature = await shell.engine.add_creature(
            wanted.config,
            graph=graph_id,
            io="hosted",
            name=wanted.name,
            llm=wanted.llm or None,
            settings=asking_first(),
        )
        await shell.engine.enroll_members(graph_id)
        return creature.name
    if not wanted.machine:
        return await adding.add(wanted.config, wanted.name, wanted.llm)
    return await adding.add_there(
        wanted.config, wanted.name, wanted.machine, wanted.folder, channel, wanted.llm
    )


def named(machine: str) -> str:
    return say("the server") if machine == HOST_NODE else machine


async def ask_machine(shell: "KtuiShell", adding: Any) -> tuple[str, str] | None:
    """The machine of the session and the one that was picked, empty where there is no
    other; None when the user left. ``adding`` is None for a session of ktui itself."""
    if adding is None:
        return "", ""
    home, others = await adding.machines()
    if not others:
        return home, ""
    machine = await _pick_machine(shell, home, others)
    return None if machine is None else (home, machine)


async def _pick_machine(shell: "KtuiShell", home: str, others: list[str]) -> str | None:
    items = [{"label": named(home), "detail": say("in this session"), "value": home}]
    items += [{"label": named(one), "value": one} for one in others]
    return await shell.panel(Picker(items=items, title=say("Where it runs")))


async def ask_folder(shell: "KtuiShell", adding: Any, machine: str) -> str:
    """Where it works on ``machine``, asked until that is there; empty: left."""
    question = say("Its folder on {machine}", machine=named(machine))
    folder = await adding.folder(machine)
    while True:
        typed = await shell.panel(Prompt(question=question, value=folder, marked=True))
        folder = str(typed or "").strip()
        if not folder or await adding.has_folder(machine, folder):
            return folder
        shell.app.notify(
            say("the folder {folder} is not there", folder=folder), "error"
        )


async def _pick_config(shell: "KtuiShell", adding: Any, machine: str) -> str:
    """An installed creature, or a path that is typed."""
    items = await _offered(adding, machine) if adding is not None else _installed()
    items.append(
        {"label": say("a config path…"), "value": BY_PATH, "group": say("other")}
    )
    picked = await shell.panel(
        Picker(
            items=items,
            title=say("Add a creature"),
            placeholder=say("type to filter installed creatures"),
            sidebar=True,
            max_visible=10,
        )
    )
    if picked != BY_PATH:
        return str(picked or "")
    typed = Prompt(question=say("Creature config path"), placeholder="./creatures/x")
    return str(await shell.panel(typed) or "").strip()


def _installed() -> list[dict[str, str]]:
    try:
        entries = [e for e in scan_catalog() if e.type == "creature"]
    except Exception as exc:
        logger.warning("installed creatures not listed", error=str(exc))
        return []
    return [
        _item(e.name, e.described(system_language()), str(e.path), e.source)
        for e in entries
    ]


async def _offered(adding: Any, machine: str) -> list[dict[str, str]]:
    items = []
    for one in await adding.offered(machine):
        path = str(one["path"])
        package = path[1:].partition("/")[0] if path.startswith("@") else ""
        group = say("brought from the server") if one.get("from_here") else package
        about = other_languages(one).get(system_language()) or one.get("description")
        items.append(_item(str(one["name"]), about, path, group))
    return items


def _item(name: str, about: str | None, path: str, group: str | None) -> dict[str, str]:
    return {
        "label": name,
        "detail": one_line(about or path, 60),
        "value": path,
        "group": group or say("installed"),
    }
