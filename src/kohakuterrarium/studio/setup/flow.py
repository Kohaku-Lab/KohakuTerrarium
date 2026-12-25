"""The actions of setup, shared by the terminal, the web page and the phone."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup import (
    approvals,
    offers,
    readiness,
    start,
    state,
    view,
)
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.detect import Sources, find_sources
from kohakuterrarium.studio.setup.problems import SetupProblem
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.studio.setup.connect.attempt import Attempt

logger = get_logger(__name__)

new_attempt = deferred("kohakuterrarium.studio.setup.connect.attempt:Attempt")
way_back = deferred("kohakuterrarium.studio.setup.tutorial.kept:way_back")


class SetupFlow:
    """Shows where setup stands and carries out what the user chose."""

    def __init__(self) -> None:
        self._sources: Sources | None = None
        self._beginning = asyncio.Lock()

    def needed(self) -> bool:
        """Whether setup should open by itself."""
        return readiness.needed(state.load())

    def begin(self) -> bool:
        """Setup is on screen: a session saved meanwhile does not end it.

        Returns whether it is there for the first time.
        """
        if state.load().begun or not self.needed():
            return False
        state.update(begun=True)
        return True

    def fresh(self) -> bool:
        """Whether this is the first run and nothing was answered yet."""
        known = state.load()
        return known.begun and not known.first_answer

    def first_start(self) -> bool:
        """Whether a terminal shows setup for the very first time; true only once."""
        if not self.fresh() or state.load().started:
            return False
        state.update(started=True)
        return True

    def answers(self) -> bool:
        """Whether sessions of this KT have something that answers."""
        known = state.load()
        return bool(readiness.usable_model() or readiness.own_creature(known))

    async def view(
        self, lang: str = "en", *, here: Path | None = None, search: bool = False
    ) -> dict[str, Any]:
        """The current state for a screen; ``search`` looks for sources again."""
        if search:
            async with self._beginning:
                if await asyncio.to_thread(self.begin):
                    await asyncio.to_thread(self._bring_creatures)
            self._sources = await find_sources()
        return await asyncio.to_thread(
            lambda: view.build(state.load(), self._sources, lang=lang, here=here)
        )

    def _bring_creatures(self) -> None:
        """Whichever way the user goes on, there are creatures to choose from."""
        if not start.ready_made_available():
            return
        try:
            start.prepare_ready_made()
        except KTError as error:
            logger.warning("the first creatures are not installed", error=str(error))

    def connect(self, request: ConnectRequest, lang: str = "en") -> "Attempt":
        """Prepare an attempt; iterate its ``events()`` to run it."""
        return new_attempt(request, lang)

    async def choose_start(self, choice: str) -> str:
        """Begin with ready-made creatures or with an own one; returns its reference."""
        prepare = {"ready": start.prepare_ready_made, "own": start.prepare_own}
        if choice not in prepare:
            raise InvalidRequestError(f"Unknown start: {choice}")
        creature = await asyncio.to_thread(prepare[choice])
        chosen = "" if choice == "ready" else creature
        await asyncio.to_thread(state.update, creature=chosen, start=choice)
        return creature

    def take_ready_made(self) -> None:
        """Begin with the ready-made creatures that have just been installed."""
        state.update(creature="", start="ready")

    def chosen_start(self) -> str:
        """How this first run begins when the user has said so already, or empty."""
        return state.load().start if self.fresh() else ""

    async def offers(
        self, lang: str = "en", *, user_id: int | None = None
    ) -> list[dict[str, Any]]:
        """The recommended packages worth a word to this user, until taken or put away."""

        def shown() -> list[dict[str, Any]]:
            return [offer.view(lang) for offer in offers.waiting(user_id=user_id)]

        return await asyncio.to_thread(shown)

    async def take(self, package: str, lang: str = "en") -> dict[str, Any]:
        """Install a recommended package: ``offer`` as it is then, and ``problem``."""
        try:
            offer = await offers.take(package)
        except SetupProblem as failed:
            return {"offer": None, "problem": failed.problem.view(lang)}
        shown = await asyncio.to_thread(offer.view, lang)
        return {"offer": shown, "problem": None}

    def put_away(self, package: str, *, user_id: int | None = None) -> None:
        """Do not mention a recommended package to this user again."""
        offers.put_away(package, user_id=user_id)

    def way_back(self, lang: str) -> str:
        """One line that leads back to the demo; empty without one, or with a model."""
        return "" if self.answers() else way_back(lang)

    def choose_approvals(self, choice: str) -> None:
        """Whether creatures ask before they change something, in the whole KT.

        ``ask`` holds for the sessions from now on; ``free`` also for every
        creature that is running, and for what it is asking right now.
        """
        if choice not in ("ask", "free"):
            raise InvalidRequestError(f"Unknown answer: {choice}")
        approvals.choose(choice == "ask")

    async def first_creature(self) -> str:
        """The creature of the first session; empty when it has to be fetched."""
        known = state.load()
        if known.creature:
            return known.creature
        if not start.ready_made_available():
            return ""
        return await asyncio.to_thread(start.prepare_ready_made)

    def first_folder(self, here: Path | None) -> Path:
        """Where the first session works when the user stands in ``here``."""
        return start.start_folder(here)

    def first_answer(self) -> None:
        """Remember that the first question was answered."""
        if not state.load().first_answer:
            state.update(first_answer=True)

    def dismiss(self) -> None:
        """Leave setup; it does not open by itself again."""
        state.update(dismissed=True)

    def reopen(self) -> None:
        """Start over from Settings or ``kt setup``."""
        state.update(lambda old: replace(old, dismissed=False, lesson=""))

    def withdraw(self, source: str) -> None:
        """Stop using the login of another application."""
        try:
            login_consent.withdraw(source)
        except ValueError as error:
            raise InvalidRequestError(str(error)) from error


__all__ = ["SetupFlow"]
