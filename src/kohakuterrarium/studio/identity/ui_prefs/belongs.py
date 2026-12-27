"""Which preferences belong to one device and which go with the user, each with its reason.

A name that ends with a dot stands for all that begin with it. What stands nowhere here
goes with the user.
"""

OF_THE_DEVICE: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Each screen stands in its own light.",
        ("theme",),
    ),
    (
        "A size fits one screen and the distance it is read from.",
        ("kt-desktop-zoom", "kt-mobile-zoom", "kt-reading-size", "kt.textSizes"),
    ),
    (
        "The layout and what Enter does depend on the screen, a finger, a keyboard.",
        ("kt.density.override", "kt.room.faces", "kt.enter"),
    ),
    (
        "Figures take room and power, which a phone has less of.",
        ("kt.looks", "kt.looks."),
    ),
    (
        "A browser is allowed to notify by itself, and a sound is heard where it plays.",
        ("kt.attention.",),
    ),
    (
        "Panels are as wide and as open as the window has room for.",
        (
            "kt.rail.width",
            "kt.rail.collapsed",
            "kt.touch.list.width",
            "kt.lab.recent.",
            "kt.studio.talkWidth",
            "kt.v2.rail.",
            "kt.v2.members.",
            "kt.v2.side.width",
            "kt.v2.window.width",
            "kt.v2.dock.expanded",
            "kt.v2.ws.filesWidth",
            "kt.v2.ws.chatWidth",
        ),
    ),
    (
        "How much of a graph can be read depends on the screen.",
        ("kt.graph.prefs.v1",),
    ),
    (
        "A window that floats over the page covers a small screen.",
        ("kt.overlayVisibility.", "kt.petSelection."),
    ),
    (
        "Voices are those installed there, and talking wants its microphone.",
        ("kt.voice.voice", "kt.voice.rate", "kt.voice.talk"),
    ),
)
OF_THE_USER: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "The user reads and speaks the same languages everywhere, and pauses as long.",
        ("kt-locale", "kt.voice.language", "kt.voice.pause", "kt.voice.words"),
    ),
    (
        "Which answers are read aloud is a way to work with creatures.",
        ("kt.voice.read",),
    ),
    (
        "It decides what creatures are told, not how the page looks.",
        ("kt.workspace.tellOpenFile",),
    ),
    (
        "Work goes on at another device with the same models and folders.",
        ("kt.models.recent", "kt.newSession."),
    ),
    (
        "The user allows a host and learns a page once.",
        ("kt.page.hosts", "kt.lessons."),
    ),
    (
        "The desktop app keeps these itself; here a manager reads and sets them.",
        ("kt.desktop.",),
    ),
    (
        "An extension puts what belongs to a device into its storage.",
        ("kt.ext.",),
    ),
)

_NAMES = frozenset(name for _, names in OF_THE_DEVICE for name in names)
_BEGINNINGS = tuple(name for name in _NAMES if name.endswith("."))


def names_of_the_device() -> list[str]:
    """The names of :data:`OF_THE_DEVICE`; one with a dot at its end is a beginning."""
    return sorted(_NAMES)


def is_of_the_device(key: str) -> bool:
    return key in _NAMES or key.startswith(_BEGINNINGS)


__all__ = ["OF_THE_DEVICE", "OF_THE_USER", "is_of_the_device", "names_of_the_device"]
