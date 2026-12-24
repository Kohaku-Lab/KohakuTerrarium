"""The machines that heard the channels of the sessions here, saved with each."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.session.machines import HEARD_BY_KEY
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Hearers:
    """Who heard each channel of a graph; the next process of its session knows it too.

    A graph without a session file has none.
    """

    def __init__(self, engine: Any) -> None:
        self._engine = engine
        # Graph -> its open file and channel -> machine -> sessions, as read from it.
        self._known: dict[str, tuple[Any, dict[str, dict[str, list[str]]]]] = {}

    def of(self, graph_id: str, channel: str) -> set[str]:
        return set(self._of(graph_id).get(channel, {}))

    def only_in(self, graph_id: str, channel: str, session: str) -> set[str]:
        """The machines where ``session`` alone heard a channel."""
        heard = self._of(graph_id).get(channel, {})
        return {node for node, sessions in heard.items() if sessions == [session]}

    def note(self, graph_id: str, channel: str, node: str, session: str | None) -> None:
        """A session of a machine hears a channel from now on; an older host names none."""
        heard = self._of(graph_id).setdefault(channel, {})
        known = heard.get(node)
        now = sorted({*(known or ()), *([session] if session else ())})
        if now != known:
            heard[node] = now
            self._save(graph_id)

    def forget(self, graph_id: str, channel: str, node: str) -> None:
        """A machine does not hear a channel any more."""
        if self._of(graph_id).get(channel, {}).pop(node, None) is not None:
            self._save(graph_id)

    def leave(
        self, graph_id: str, channel: str, node: str, sessions: Iterable[str]
    ) -> None:
        """Sessions of a machine do not hear a channel any more, others there do."""
        heard = self._of(graph_id).get(channel, {})
        if left := set(heard.get(node, ())) & set(sessions):
            heard[node] = [one for one in heard[node] if one not in left]
            self._save(graph_id)

    def _of(self, graph_id: str) -> dict[str, dict[str, list[str]]]:
        if (store := self._engine._session_stores.get(graph_id)) is None:
            self._known.pop(graph_id, None)
            return {}
        if graph_id not in self._known or self._known[graph_id][0] is not store:
            saved = store.meta.get(HEARD_BY_KEY)
            saved = saved if isinstance(saved, dict) else {}
            heard = {one: dict(on) for one, on in saved.items()}
            self._known[graph_id] = store, heard
        return self._known[graph_id][1]

    def _save(self, graph_id: str) -> None:
        if graph_id not in self._known:
            return
        store, heard = self._known[graph_id]
        saved = {one: on for one, on in heard.items() if on}
        try:
            store.meta[HEARD_BY_KEY] = saved
        except Exception as exc:  # noqa: BLE001 - only the next process misses it
            logger.warning("who hears is not saved", graph_id=graph_id, error=str(exc))


__all__ = ["Hearers"]
