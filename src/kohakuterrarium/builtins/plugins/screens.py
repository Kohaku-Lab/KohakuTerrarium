"""One picture of each screen a creature worked at in a turn, for the conversation."""

from collections.abc import Callable
from uuid import uuid4

from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.screen.kept import SCREEN_KEPT, keep
from kohakuterrarium.screen.source import Source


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
