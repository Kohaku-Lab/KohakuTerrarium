"""Pictures of creatures: on the Graph page, and while one is chosen (``/look``)."""

import asyncio
from functools import cache
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Image, Node, Picker, Stack, Text

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.looks.made import MadeLooks, looks_folder
from kohakuterrarium.looks.own import look_names, small_picture
from kohakuterrarium.terminal.ktui.around.kt import named
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.remote.absence import absence_of
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.start.sessions import session_dir
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.creature.looks import give_look

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

LOOKS = "/api/looks"
# Below this height the words need the rows of the picture beside them.
TALL = 34
BESIDE = 24
CHOOSING = 34
AT_RANDOM = {"label": "At random", "value": ""}


@cache
def _own(look: str, columns: int) -> Image | None:
    """One of KT's own, as many columns wide."""
    path = small_picture(look)
    return Image.from_file(path, width=columns, alt="") if path else None


class Pictures:
    """The pictures drawn so far; those of a look the user made come from the server."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self._made: dict[tuple[str, int], Image | None] = {}

    def of(self, look: str, columns: int) -> Image | None:
        """The picture as far as it is there; one still to be read comes with a refresh."""
        if not look:
            return None
        if (own := _own(look, columns)) is not None:
            return own
        at = (look, columns)
        if at not in self._made:
            self._made[at] = None
            self.shell.spawn(self._fetch(at))
        return self._made.get(at)

    async def _fetch(self, at: tuple[str, int]) -> None:
        if await self.read(*at) is not None:
            self.shell.refresh()

    async def read(self, look: str, columns: int) -> Image | None:
        """The picture, asked for when it is not there."""
        at = (look, columns)
        if (found := _own(look, columns) or self._made.get(at)) is not None:
            return found
        try:
            if self.shell.kt.session is None:
                source = await asyncio.to_thread(_made_here().picture, look, "still")
            else:
                at_server = f"{LOOKS}/{named(look)}/still.webp"
                source = await self.shell.kt.content(at_server)
        except (RemoteError, NotFoundError):
            return None
        self._made[at] = Image.from_file(source, width=columns, alt="")
        return self._made[at]

    async def made(self) -> list[dict[str, Any]]:
        """The looks the user has made."""
        if self.shell.kt.session is None:
            return await asyncio.to_thread(_made_here().all)
        try:
            return (await self.shell.kt.get(LOOKS))["looks"]
        except RemoteError:
            return []


def _made_here() -> MadeLooks:
    """The looks made on this computer."""
    return MadeLooks([looks_folder(session_dir())])


class Beside:
    """The picture of the creature the Graph page is on, above what is said about it."""

    def __init__(self, shell: "KtuiShell", parent: Node):
        self.shell = shell
        self._parent = parent
        self._shown: Image | None = None
        self._node: Node | None = None

    def show(self, creature: Any) -> None:
        shell, picture = self.shell, None
        if creature is not None and shell.config.pictures and shell.size[1] >= TALL:
            picture = shell.pictures.of(getattr(creature, "look", "") or "", BESIDE)
        if picture is self._shown:
            return
        if self._node is not None:
            self._node.remove()
        self._shown = picture
        self._node = None
        if picture is not None:
            self._node = self._parent.add(Stack([picture, Text("")]), index=1)


async def choose_look(
    shell: "KtuiShell", now: str, title: str, at_random: bool = False
) -> str | None:
    """A look by its name and then its picture; None when none was chosen."""
    made = await shell.pictures.made()
    names = {**look_names(), **{one["id"]: one["name"] for one in made}}
    first = [{**AT_RANDOM, "label": say(AT_RANDOM["label"])}] if at_random else []
    while True:
        rows = first + [{"label": name, "value": look} for look, name in names.items()]
        rows = [{**row, "current": row["value"] == now} for row in rows]
        picked = await shell.panel(Picker(items=rows, title=title, max_visible=10))
        if not picked:
            return picked
        now = str(picked)
        picture = await shell.pictures.read(now, CHOOSING)
        body = [picture or Text(say("no picture"), tone="muted")]
        keys = {"u": "use this one", "o": "another one"}
        rows = CHOOSING // 2 + 1
        match await read(shell, names[now], body, keys, rows):
            case "u":
                return now
            case "o":
                continue
            case _:
                return None


async def change_look(shell: "KtuiShell", entry: "Entry | None" = None) -> None:
    """Another picture for the creature of ``entry``, else for that of the conversation."""
    creature = (entry or shell.focused).creature
    if (away := absence_of(creature)) is not None:
        shell.app.notify(say("{machine} is away", machine=away.machine), "warning")
        return
    title = say("Look of {name}", name=creature.name)
    look = await choose_look(shell, getattr(creature, "look", "") or "", title)
    if not look:
        return
    try:
        if shell.kt.session is None:
            await give_look(shell.engine, creature, look)
        else:
            await shell.engine.set_look(creature.creature_id, look)
    except RemoteError as exc:
        shell.kt.refused(exc)
        return
    shell.refresh()
    shell.app.notify(say("{name} looks different now", name=creature.name), "success")


__all__ = ["Beside", "Pictures", "change_look", "choose_look"]
