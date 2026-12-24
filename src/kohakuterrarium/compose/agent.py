"""Steps that a creature answers: one that stays, one made for each call, or one
that already lives in a terrarium.

``agent()`` and ``factory()`` take configs, paths, or package references. Without
a supplied engine they own a private :class:`Terrarium`; with a shared engine,
closing removes only their creature. ``step()`` borrows a creature and never
closes it.
"""

import asyncio
import copy
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, aclosing, asynccontextmanager
from dataclasses import is_dataclass
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from pydantic import BaseModel
from pydantic_core import to_json

from kohakuterrarium.compose.core import BaseRunnable, value_is_given
from kohakuterrarium.compose.form import AnswerForm
from kohakuterrarium.compose.record import StepRecord, recorded_step
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.turn import TurnEnded
from kohakuterrarium.errors import FlowStoppedError, TurnError
from kohakuterrarium.terrarium import Creature, Terrarium

# One question and its corrections at a time for each creature.
_ASKING: "WeakKeyDictionary[Agent, asyncio.Lock]" = WeakKeyDictionary()


def as_text(value: Any) -> str:
    """What a creature reads of a value: several answers as paragraphs, data as JSON."""
    if isinstance(value, str):
        return value
    if isinstance(value, (tuple, list)):
        return "\n\n".join(as_text(part) for part in value)
    if isinstance(value, (dict, BaseModel)) or is_dataclass(value):
        return to_json(value, indent=2, fallback=str).decode()
    return str(value)


# Steps.


class CreatureStep(BaseRunnable):
    """A step one creature answers, in a turn of its own.

    It fails when the turn failed, was ended by a plugin or did not run, and
    raises ``FlowStoppedError`` when a person stopped the creature.
    """

    _form: AnswerForm | None = None
    _tries = 1

    def _asked(self) -> AbstractAsyncContextManager[Creature]:
        """The creature to ask, for the length of one step."""
        raise NotImplementedError

    @property
    def _label(self) -> str:
        raise NotImplementedError

    def returns(self, kind: Any, *, tries: int = 3) -> "CreatureStep":
        """The same step, whose answer is read as ``kind`` instead of text.

        ``kind`` is a pydantic model or another type pydantic can check, such as
        ``list[str]``. An answer that does not fit goes back to the creature with
        the reason, until it has given ``tries`` answers.
        """
        if tries < 1:
            raise ValueError(f"tries has to be 1 or more, got {tries}")
        typed = copy.copy(self)
        typed._form, typed._tries = AnswerForm(kind), tries
        return typed

    async def run(self, input: Any) -> Any:
        commands = value_is_given()
        with recorded_step(self._label, input) as step:
            async with self._asked() as creature:
                step.name = creature.name
                async with _ASKING.setdefault(creature.agent, asyncio.Lock()):
                    step.output = await self._answer(
                        creature, as_text(input), step, commands
                    )
            return step.output

    async def _answer(
        self, creature: Creature, message: str, step: StepRecord, commands: bool
    ) -> Any:
        if self._form is None:
            return await _take_turn(creature, message, step, commands)
        text = await _take_turn(
            creature, self._form.asked_with(message), step, commands
        )
        for given in range(1, self._tries + 1):
            try:
                return self._form.read(text)
            except ValueError as fault:
                if given == self._tries:
                    raise TurnError(
                        f"{creature.name} gave no {self._form.name} in {given} "
                        f"answers: {fault}"
                    ) from fault
                again = self._form.asked_again(fault)
            text = await _take_turn(creature, again, step, False)

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self._label}>"


class AgentRunnable(CreatureStep):
    """Persistent agent whose conversation state carries across calls."""

    def __init__(self, session: "_EngineChatSession"):
        self._session = session

    @asynccontextmanager
    async def _asked(self) -> AsyncIterator[Creature]:
        yield self._session.creature

    @property
    def _label(self) -> str:
        return self._session.creature.creature_id

    async def close(self) -> None:
        """Stop the underlying session and release its engine resources."""
        await self._session.stop()

    async def __aenter__(self) -> "AgentRunnable":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()


class AgentFactory(CreatureStep):
    """Create and destroy an isolated agent session for every call."""

    def __init__(
        self,
        config: AgentConfig | str | Path,
        *,
        engine: Terrarium | None = None,
        pwd: str | Path | None = None,
        llm: Any = None,
        drive_config: Any = None,
        drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
        drive_store: Any = None,
        io: str = "none",
    ):
        self._config = config
        self._engine = engine
        self._pwd = pwd
        self._llm = llm
        self._io = io
        self._drive = (
            drive_config,
            None if drive_registrations is None else tuple(drive_registrations),
            drive_store,
        )

    @asynccontextmanager
    async def _asked(self) -> AsyncIterator[Creature]:
        session = await _engine_session(
            self._config,
            engine=self._engine,
            pwd=self._pwd,
            llm=self._llm,
            drive=self._drive,
            io=self._io,
        )
        try:
            yield session.creature
        finally:
            await session.stop()

    @property
    def _label(self) -> str:
        if isinstance(self._config, AgentConfig):
            return self._config.name
        return str(self._config)


class ResidentStep(CreatureStep):
    """A creature that lives in a terrarium, taking its turn in a flow."""

    def __init__(self, creature: Creature):
        if not isinstance(creature, Creature):
            raise TypeError(
                f"step() needs a creature of a terrarium, got {type(creature).__name__}"
            )
        self._creature = creature

    @asynccontextmanager
    async def _asked(self) -> AsyncIterator[Creature]:
        yield self._creature

    @property
    def _label(self) -> str:
        return self._creature.name


async def _take_turn(
    creature: Creature, message: str, step: StepRecord, commands: bool
) -> str:
    """The creature's answer to ``message``, given in a turn of its own.

    Cancelling withdraws the message and stops its turn.
    """
    result = None
    turn = creature.run_stream(message, source="chat", commands=commands)
    async with aclosing(turn) as events:
        async for event in events:
            step.report(event)
            if isinstance(event, TurnEnded):
                result = event.result
    match result.status:
        case "ok":
            return result.text.strip()
        case "interrupted" if result.interrupted_by_user:
            raise FlowStoppedError(f"{creature.name} was stopped")
        case "stopped":
            raise TurnError(result.error or "a plugin ended the turn")
        case "rejected":
            raise TurnError(f"{creature.name} is paused or stopping")
        case status:
            raise TurnError(result.error or f"the turn of {creature.name}: {status}")


# Public constructors.


async def agent(
    config: AgentConfig | str | Path,
    *,
    engine: Terrarium | None = None,
    pwd: str | Path | None = None,
    llm: Any = None,
    drive_config: Any = None,
    drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
    drive_store: Any = None,
    io: str = "none",
) -> AgentRunnable:
    """Create and start a persistent :class:`AgentRunnable`.

    Args:
        config: Agent config, path, or package reference.
        engine: Shared engine, or ``None`` to create an owned private engine.
        pwd: Creature working directory without changing process state.
        llm: Profile name, profile object, or provider instance.
        drive_config: Drive configuration for a private engine.
        drive_registrations: Drive registrations for a private engine.
        drive_store: Drive store for a private engine.
        io: As for ``Terrarium.add_creature``; ``"headless"`` also keeps the
            answer off the console.

    Usage::

        async with await agent("@kt-biome/creatures/swe", llm="fast") as a:
            result = await (a >> process)(task)
    """
    session = await _engine_session(
        config,
        engine=engine,
        pwd=pwd,
        llm=llm,
        drive=(
            drive_config,
            None if drive_registrations is None else tuple(drive_registrations),
            drive_store,
        ),
        io=io,
    )
    return AgentRunnable(session)


def factory(
    config: AgentConfig | str | Path,
    *,
    engine: Terrarium | None = None,
    pwd: str | Path | None = None,
    llm: Any = None,
    drive_config: Any = None,
    drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
    drive_store: Any = None,
    io: str = "none",
) -> AgentFactory:
    """Create a lazy factory that uses a fresh agent for each call.

    Drive arguments apply only when the factory owns its engine. ``io`` is as
    for ``Terrarium.add_creature``; ``"headless"`` also keeps the answers off
    the console.

    Usage::

        specialist = factory(make_config("coder"), llm=my_provider)
        result = await specialist("Write a function that ...")
    """
    return AgentFactory(
        config,
        engine=engine,
        pwd=pwd,
        llm=llm,
        drive_config=drive_config,
        drive_registrations=drive_registrations,
        drive_store=drive_store,
        io=io,
    )


def step(creature: Creature) -> ResidentStep:
    """Use a creature that already lives in a terrarium as a step.

    It keeps its conversation, its session and its place in the terrarium; the
    flow only decides when it is asked.

    Usage::

        async with Terrarium(session_dir="sessions") as engine:
            await engine.apply_recipe("my-team")
            draft = step(engine["writer"]) >> step(engine["reviewer"])
            print(await draft("Write a label for the fern."))
    """
    return ResidentStep(creature)


# Engine-backed session adapter.


class _EngineChatSession:
    """A creature with the engine it was made in, private or shared."""

    def __init__(
        self, engine: Terrarium, creature: Creature, *, owns_engine: bool
    ) -> None:
        self._engine = engine
        self.creature = creature
        self._owns_engine = owns_engine

    async def stop(self) -> None:
        if self._owns_engine:
            await self._engine.shutdown()
        else:
            await self._engine.remove_creature(self.creature.creature_id)


async def _engine_session(
    config: AgentConfig | str | Path,
    *,
    engine: Terrarium | None,
    pwd: str | Path | None,
    llm: Any,
    drive: "tuple[Any, tuple[Any, ...] | None, Any]" = (None, None, None),
    io: str = "none",
) -> _EngineChatSession:
    owns_engine = engine is None
    if owns_engine:
        drive_config, drive_registrations, drive_store = drive
        engine = Terrarium(
            drive_config=drive_config,
            drive_registrations=drive_registrations,
            drive_store=drive_store,
        )
        await engine.__aenter__()
    try:
        spec = str(config) if isinstance(config, (str, Path)) else config
        creature = await engine.add_creature(spec, pwd=pwd, llm=llm, io=io)
        # A flow has its own retries and fallbacks, which a long wait would hold up.
        if creature.agent.config.outage is None:
            creature.agent.outage.own = False
    except BaseException:
        if owns_engine:
            await engine.shutdown()
        raise
    return _EngineChatSession(engine, creature, owns_engine=owns_engine)
