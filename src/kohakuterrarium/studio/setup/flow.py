"""The actions of setup, shared by the terminal, the web page and the phone."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup import (
    approvals,
    installs,
    offers,
    readiness,
    start,
    state,
    view,
)
from kohakuterrarium.studio.setup.connect import kept as kept_attempts
from kohakuterrarium.studio.setup.connect.kept import KeptAttempt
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
        self._attempt: KeptAttempt | None = None
        # Held while one attempt takes the place of another, here and in ``setup.json``.
        self._changing = asyncio.Lock()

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
        shown = await asyncio.to_thread(
            lambda: view.build(state.load(), self._sources, lang=lang, here=here)
        )
        attempt = await self.attempt(lang)
        return {**shown, "attempt": attempt.view() if attempt else None}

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

    async def begin_attempt(
        self, request: ConnectRequest, lang: str = "en"
    ) -> KeptAttempt:
        """Run an attempt that goes on without a screen, in place of the one before."""
        async with self._changing:
            request = kept_attempts.with_key(request, self._attempt)
            attempt = KeptAttempt(request, self.connect(request, lang))
            await self._put_away()
            trying = kept_attempts.remembered(request)
            await asyncio.to_thread(state.update, trying=trying)
            self._attempt = attempt
            attempt.begin()
            return attempt

    async def attempt(self, lang: str = "en") -> KeptAttempt | None:
        """The attempt a screen can come back to: one that runs, or whose end the user
        has not answered. One that ended with KT is told as broken off."""
        async with self._changing:
            if self._attempt is None:
                if trying := (await asyncio.to_thread(state.load)).trying:
                    self._attempt = kept_attempts.broken_off(trying, lang)
            elif self._attempt.connected and not self._attempt.running:
                self._attempt = None
                await asyncio.to_thread(kept_attempts.forget)
            return self._attempt

    async def end_attempt(self) -> None:
        """Stop the attempt; there is nothing to come back to."""
        async with self._changing:
            await self._put_away()

    async def _put_away(self) -> None:
        attempt, self._attempt = self._attempt, None
        if attempt is not None:
            await attempt.cancel()
        await asyncio.to_thread(kept_attempts.forget)

    async def choose_start(self, choice: str) -> str:
        """Prepare to begin with ready-made creatures or with an own one; returns the
        reference. The creature of a program stays the first one where KT has no model.
        """
        if choice not in ("ready", "own"):
            raise InvalidRequestError(f"Unknown start: {choice}")
        known = await asyncio.to_thread(state.load)
        if model := await asyncio.to_thread(readiness.own_model, known):
            await asyncio.to_thread(state.update, start=choice)
            if choice == "ready":
                return known.creature
            return await asyncio.to_thread(start.prepare_own, model)
        ready = choice == "ready"
        prepare = start.prepare_ready_made if ready else start.prepare_own
        creature = await asyncio.to_thread(prepare)
        chosen = "" if ready else creature
        await asyncio.to_thread(state.update, creature=chosen, start=choice)
        return creature

    async def begin_with(self, choice: str) -> dict[str, str]:
        """The creature of :meth:`choose_start` for a screen that does not wait for it:
        ``waits`` names the package that is being fetched for it, or is empty."""
        fetched = choice != "ready" or await asyncio.to_thread(self._is_here)
        if fetched:
            return {"creature": await self.choose_start(choice), "waits": ""}
        await installs.begin(installs.STARTER)
        await asyncio.to_thread(self.take_ready_made)
        return {"creature": start.READY_CREATURE, "waits": installs.STARTER}

    @staticmethod
    def _is_here() -> bool:
        return bool(readiness.own_model(state.load())) or start.ready_made_available()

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
        creature that is running, and for what it is asking right now. ``later`` leaves
        what holds, and the question is not put again.
        """
        if choice == "later":
            state.update(approvals_later=True)
            return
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

    def close_offer(self) -> None:
        """The start page asks no more how to begin."""
        state.update(offer_closed=True)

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
