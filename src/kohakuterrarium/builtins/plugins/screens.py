"""What the end of a turn means for the screens a creature works at.

One picture of each stays in the conversation, and a creature that ended its turn while
the user had the screen wakes once it is handed back.
"""

from collections.abc import Callable
from urllib.parse import urlsplit
from uuid import uuid4

from kohakuterrarium.core.recovery.outage import go_on_event
from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.screen.kept import SCREEN_KEPT, keep
from kohakuterrarium.screen.source import Source
from kohakuterrarium.session.history.inbound import SCREEN_RETURNED

# What the inputs of the user are called to the creature.
DEEDS = {
    "clicked": ("down", "up", "click", "drag"),
    "typed": ("key", "type"),
    "opened pages": ("go", "history"),
    "changed the tabs": ("tab", "new_tab", "close_tab"),
    "chose from a list": ("choose",),
    "answered the page's question for files": ("file", "files"),
    "answered a dialog": ("answer",),
}


class TurnPictures:
    """Knows the first call of the turn at each place, and tells of its screen at the end."""

    def __init__(self) -> None:
        self._first: dict[str, str] = {}

    def began(self, place: str, job_id: str | None) -> None:
        """A call works at ``place``; one of a sub-agent has no ``job_id`` here."""
        if place and job_id:
            self._first.setdefault(place, job_id)

    async def turn_ended(
        self, context: PluginContext | None, source_of: Callable[[str], Source | None]
    ) -> None:
        first, self._first = self._first, {}
        router = getattr(context and context.host_agent, "output_router", None)
        if router is None:
            return
        store = context.session_store

        def write(path: str, picture: bytes) -> str:
            return artifact_served_url(store, path, store.write_artifact(path, picture))

        for place, job_id in first.items():
            source = source_of(place)
            told = {"place": place, "picture": ""}
            if source is not None:
                told = await keep(source, uuid4().hex, store and write)
            router.notify_activity(
                SCREEN_KEPT, "", metadata={"job_id": job_id, "screen": told}
            )


def wake_on_return(context: PluginContext | None, source: Source) -> None:
    """Wake the creature when the user, who has ``source`` now, hands it back."""

    def told(did: list[str]) -> None:
        text = f"The user has given the {_name(source)} back to you. {_said(did)}"
        event = go_on_event(SCREEN_RETURNED, text, "the user gave the screen back")
        context.inject_event(event)

    if context is not None:
        source.control.on_return(told)


def _name(source: Source) -> str:
    """The screen in words, a browser with the website that is in front."""
    about = source.about()
    if "tabs" not in about:
        return f"screen {source.where}"
    front = [tab["url"] for tab in about["tabs"] if tab["id"] == about["tab"]]
    host = urlsplit(front[0]).hostname if front else ""
    return f"browser, which shows {host} now," if host else "browser"


def _said(did: list[str]) -> str:
    deeds = [name for name, kinds in DEEDS.items() if set(kinds) & set(did)]
    if not deeds:
        return "They changed nothing there. Go on with what you were doing."
    listed = " and ".join(filter(None, (", ".join(deeds[:-1]), deeds[-1])))
    return f"They {listed} there. Go on with what you were doing."
