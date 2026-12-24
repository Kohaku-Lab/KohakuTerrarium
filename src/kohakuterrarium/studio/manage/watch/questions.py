"""Questions that nobody answers end after a while, so their creatures go on."""

from typing import Any

from kohakuterrarium.session.files import same_session
from kohakuterrarium.studio.manage.send import answer_there
from kohakuterrarium.studio.manage.unattended import started_by
from kohakuterrarium.studio.manage.views import Member, SessionView
from kohakuterrarium.studio.manage.watch.listener import Listener
from kohakuterrarium.terrarium.service.direct import (
    Question,
    close_question,
    question_of,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Questions:
    """The waiting questions of a manager's own session and of those it started."""

    def __init__(self, service: Any, engine: Any, listener: Listener) -> None:
        self._service = service
        self._engine = engine
        self._listener = listener
        self._since: dict[str, tuple[float, Question]] = {}

    def takes(self, creature: Any) -> bool:
        """Whether the manager is told of what ``creature`` asks, and answers it."""
        return self._cares_about(creature.graph_id)

    def look(self, session_id: str | None, now: float) -> None:
        """Note when the questions of that session were first seen."""
        if session_id is None or not self._cares_about(session_id):
            return
        for creature in self._engine.list_creatures():
            if creature.graph_id != session_id:
                continue
            question = question_of(creature)
            if question is not None and question.id not in self._since:
                self._since[question.id] = (now, question)

    def note(self, view: SessionView, now: float) -> None:
        """Note the questions on other machines of a session that the manager started."""
        if view.started_by.get("id") != self._listener.id:
            return
        for member in view.members:
            question = member.question
            if member.creature is None and question and question.id not in self._since:
                self._since[question.id] = (now, question)

    def next_due(self) -> float | None:
        minutes = self._listener.settings.unanswered_minutes
        if not minutes or not self._since:
            return None
        return min(since for since, _ in self._since.values()) + minutes * 60

    async def close_old(self, now: float) -> None:
        """Close what has waited too long; a creature may ask the next one then."""
        limit = self._listener.settings.unanswered_minutes * 60
        for question_id, (since, question) in list(self._since.items()):
            if not limit or since + limit > now:
                continue
            del self._since[question_id]
            asker, user = question.creature, self._listener.name
            elsewhere = isinstance(asker, Member)
            try:
                if elsewhere:
                    await answer_there(self._service, user, asker, close=True)
                else:
                    await close_question(question, user=user)
            except Exception as exc:  # noqa: BLE001 - its creature may be gone
                logger.warning("Question not closed", error=str(exc))
            if elsewhere:
                continue
            self.look(question.creature.graph_id, now)

    def _cares_about(self, session_id: str) -> bool:
        store = self._engine._session_stores.get(session_id)
        if store is None:
            return False
        home = self._listener.state.session_path
        own = bool(home) and same_session(store.path, home)
        return own or started_by(store).get("id") == self._listener.id


__all__ = ["Questions"]
