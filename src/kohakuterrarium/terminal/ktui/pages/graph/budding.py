"""Letting a creature become two, asked in a form, and taking the second one back."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import quote_of
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.profiles.access import creature_capabilities
from kohakuterrarium.terminal.ktui.format import said_line
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.budding.asked import OWN, SAME
from kohakuterrarium.terrarium.budding.descent import bud_of as here_bud_of
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

_bud_before = deferred("kohakuterrarium.studio.sessions.creature.budding:bud_before")
_bud = deferred("kohakuterrarium.studio.sessions.creature.budding:bud")
_give_back = deferred("kohakuterrarium.studio.sessions.creature.budding:give_back")

# Why there is no second creature, and why both work in one folder.
CANNOT = {
    "outside": "{name} runs outside KT: its conversation is not here, so it cannot become "
    "two.",
    "program": "{name} is run by another program, which keeps the conversation itself: it "
    "cannot become two.",
    "unsaved": "{name} has no saved session, so it cannot become two.",
    "older": "The KohakuTerrarium of its machine is older and does not know how: update it "
    "there.",
}
SAME_FOLDER = {
    "elsewhere": "it works on another computer: both change the same files",
    "not_a_repository": "no Git project, so no copy: both change the same files",
    "no_git": "Git is not installed, so no copy: both change the same files",
    "no_commit": "nothing is committed yet, so no copy: both change the same files",
    "sandbox": "its sandbox keeps it there: both change the same files",
    "limited": "this account starts no programs, so no copy: both change the same files",
}
NOW = "now"
# So many answers can be chosen as the place where the second one begins.
ANSWERS = 30


def bud_of(creature: Any) -> dict[str, str] | None:
    """The id and the name of the creature that ``creature`` came out of, if it is here."""
    if hasattr(creature, "bud_of"):
        return creature.bud_of
    return here_bud_of(creature)


def may_become_two(creature: Any) -> bool:
    """Whether to offer it: not where another program keeps the conversation."""
    told = getattr(creature, "capabilities", None)
    if told is None:
        told = creature_capabilities(creature.agent)
    return told["become_two"]


def _service(shell: "KtuiShell") -> Any:
    remote = getattr(shell.engine, "keeps_running", False)
    return None if remote else LocalTerrariumService(shell.engine)


async def become_two(shell: "KtuiShell", cid: str, task: str = "") -> None:
    """Ask how the second one shall be, and make it; its conversation comes into view."""
    entry = shell.entries[cid]
    here, name = _service(shell), entry.view.name
    known = await (_bud_before(here, cid) if here else shell.engine.bud_before(cid))
    if why := known.get("cannot"):
        shell.app.notify(say(CANNOT.get(why, CANNOT["older"]), name=name), "warning")
        return
    made: dict[str, Any] = {}

    async def save(values: dict[str, str]) -> dict[str, str]:
        turn = values["after"]
        asked = {
            "name": values["name"].strip(),
            "turn": None if turn == NOW else int(turn),
            "folder": values["folder"],
            "task": values["task"],
            "word": values["word"],
        }
        try:
            made.update(
                await (
                    _bud(here, cid, **asked) if here else shell.engine.bud(cid, **asked)
                )
            )
        except (KTError, RemoteError, ValueError) as exc:
            return {"": str(exc)}
        return {}

    title = say("{name} becomes two", name=name)
    if not await shell.forms.ask(title, _fields(entry, known, task), save):
        return
    shell.sync_creatures()
    if made["branch"]:
        said = say(
            "{name} works in a copy of its own, branch {branch}",
            name=made["name"],
            branch=made["branch"],
        )
    else:
        said = say("{name} is there now", name=made["name"])
    shell.app.notify(said, "success")
    if made["creature_id"] in shell.entries:
        shell.chrome.open(f"creature:{made['creature_id']}")


async def take_back(shell: "KtuiShell", cid: str) -> None:
    """The second one tells the first what it learned, and leaves."""
    here, name = _service(shell), shell.entries[cid].view.name
    to = await (_give_back(here, cid) if here else shell.engine.give_back(cid))
    said = say(
        "{name} writes down what {of} should know, then it leaves",
        name=name,
        of=to["name"],
    )
    shell.app.notify(said, "success")


def _fields(entry: Any, known: dict[str, Any], task: str) -> list[dict]:
    name, why = entry.view.name, known["same_folder"]
    own = {"label": say("a copy of its own, on a Git branch"), "value": OWN}
    same = {"label": say("the same folder"), "value": SAME}
    said = {
        "own": say("what is not committed comes along; its work comes back by a merge"),
        "same": say(SAME_FOLDER.get(why, SAME_FOLDER["no_git"])),
    }
    return [
        {
            "name": "name",
            "label": say("Name"),
            "value": known["name"],
            "hint": say(
                "it hears the channels {name} hears; the output wires stay with {name}",
                name=name,
            ),
        },
        {
            "name": "after",
            "label": say("Knows"),
            "control": "select",
            "value": NOW,
            "options": [
                {"label": say("everything up to now"), "value": NOW},
                *_answers(entry),
            ],
        },
        {
            "name": "folder",
            "label": say("Works in"),
            "control": "select",
            "value": SAME if why else OWN,
            "options": [same] if why else [own, same],
            "hint": said["same" if why else "own"],
        },
        {
            "name": "task",
            "label": say("To the new one"),
            "value": task,
            "hint": say("may stay empty"),
        },
        {
            "name": "word",
            "label": say("To {name}", name=name),
            "value": "",
            "hint": say("may stay empty"),
        },
    ]


def _begins(answer: str) -> str:
    """How an answer begins, on one line, with inline UI as a word."""
    return said_line(quote_of({"content": answer})["text"], 60)


def _answers(entry: Any) -> list[dict[str, str]]:
    """The last answers on screen, the newest first; the second one may begin behind each."""
    last: dict[int, str] = {}
    for message in entry.view.messages.values():
        if message.kind == "assistant" and message.turn is not None:
            last[message.turn] = message.text.strip() or last.get(message.turn, "")
    return [
        {
            "label": (
                say("up to: {answer}", answer=_begins(text))
                if text
                else say("up to an answer without words")
            ),
            "value": str(turn),
        }
        for turn, text in sorted(last.items(), reverse=True)[1 : ANSWERS + 1]
    ]


__all__ = ["become_two", "bud_of", "may_become_two", "take_back"]
