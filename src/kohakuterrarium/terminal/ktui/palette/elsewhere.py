"""What is only on the web page: its places as palette entries, which open the browser."""

from kohakuterrarium.terminal.ktui.palette.also import PLACES
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.wording.language import system_language

DOCS = "https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs"
TRANSLATED = ("zh-CN", "zh-TW")
MARK = "↗"
# where it is on the page, what it is called and what it is about; its words in ``PLACES``
ON_THE_PAGE = (
    (
        "remote",
        "settings/remote",
        "Phone and remote",
        "Use the KT on this computer from your phone, or let an agent such as ChatGPT use "
        "this computer.",
    ),
    (
        "computer",
        "settings/computer",
        "Settings for computer and browser",
        "Creatures open websites in a browser of their own and work with mouse and "
        "keyboard on a screen of their own.",
    ),
    (
        "library",
        "library",
        "Library",
        "Packages with creatures, tools and plugins",
    ),
    (
        "history",
        "history",
        "History on the web page",
        "Compare two sessions, open a session file, give a copy to another person",
    ),
    (
        "modules",
        "settings/modules",
        "Tools & Plugins",
        "How tools and plugins work in new sessions. What a creature sets itself comes first.",
    ),
    (
        "desk",
        "settings/appearance",
        "Pictures of creatures and the desktop pet",
        "which are shown and how large",
    ),
    (
        "account",
        "settings/account",
        "Account",
        "Who can sign in to this KohakuTerrarium.",
    ),
    (
        "software",
        "settings/software",
        "Version and updates",
        "The version of KohakuTerrarium, its updates, and what helps when something goes "
        "wrong.",
    ),
    (
        "startup",
        "settings/startup",
        "Startup",
        "Whether KohakuTerrarium runs after a restart of the computer.",
    ),
    (
        "storage",
        "settings/storage",
        "Files",
        "Where KohakuTerrarium keeps its files, and what of them can go.",
    ),
    (
        "audit",
        "settings/audit",
        "Security check",
        "What this KohakuTerrarium leaves open. It only tells you; nothing here is blocked.",
    ),
)


def elsewhere() -> list[Entry]:
    """The places of the page, and the documentation."""
    kind = say("on the web page")
    out = [
        Entry(
            name=say(name),
            about=say(about),
            kind=kind,
            action=f"web:{place}",
            icon=MARK,
            words=f"{name} {PLACES[which]}",
        )
        for which, place, name, about in ON_THE_PAGE
    ]
    guide = Entry(
        name=say("User guide"),
        about=say("The documentation, in the browser"),
        kind=say("documentation"),
        action="guide:",
        icon=MARK,
        words=f"User guide {PLACES['guide']}",
    )
    return [*out, guide]


def guide_address() -> str:
    """The guide of ktui in the language of the user, where there is one."""
    language = system_language()
    spoken = language if language in TRANSLATED else "en"
    return f"{DOCS}/{spoken}/guides/ktui.md"


__all__ = ["elsewhere", "guide_address"]
