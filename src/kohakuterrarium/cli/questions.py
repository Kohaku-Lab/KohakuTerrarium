"""Approvals and other questions on a plain terminal, answered by the next line typed."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.builtins.prompt_line import prompt_line
from kohakuterrarium.cli.words import say
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import (
    NO,
    SUBMIT,
    YES,
    how_to_answer,
    in_full,
)
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

said_options = deferred("kohakuterrarium.builtins.ktui.questions:said_options")
say_question = deferred("kohakuterrarium.builtins.plain_words:say")
said_prompt = deferred("kohakuterrarium.builtins.ktui.questions:said_prompt")

_ASKS = ("confirm", "selection", "ask_text", "card")
_YES_NO = {"y": "allow_once", "yes": "allow_once", "n": "deny", "no": "deny"}


class TypedAnswers:
    """Puts the questions of every creature of ``engine`` one after the other to the person
    who talks to ``focus``, whose terminal input it is.

    What the ``focus`` puts with ``ask`` is not among them: its output shows it and how
    to answer. Typing just that answers the one card that is open; other words are a
    message.
    """

    def __init__(self, engine: "Terrarium", focus: "Creature") -> None:
        self._engine, self._focus = engine, focus
        self._waiting: list[_Question] = []
        self._outputs: dict[str, _Asks] = {}
        self._over = False
        focus.agent.input.asked = self._typed
        focus.agent.input.is_asked = lambda: bool(self._waiting)
        only = EventFilter(kinds={EventKind.CREATURE_STARTED})
        self._started = engine.subscribe(only)
        for creature in engine.list_creatures():
            self._hear(creature)

    async def follow(self) -> None:
        """Hear the questions of the creatures that come later."""
        async for event in self._started:
            for creature in self._engine.list_creatures():
                if creature.creature_id == event.creature_id:
                    self._hear(creature)

    def _hear(self, creature: "Creature") -> None:
        heard = self._outputs.get(creature.creature_id)
        router = creature.agent.output_router
        if heard is None or heard.router is not router:
            talks = creature is self._focus
            self._outputs[creature.creature_id] = _Asks(self, creature, talks)
            shown = router.default_output
            if not talks and isinstance(shown, StdoutOutput):
                shown.writes_questions = False

    async def ask(self, question: "_Question") -> None:
        if self._over:
            question.leave()
            return
        self._waiting.append(question)
        if len(self._waiting) == 1:
            await self._show()

    def closed(self, event_id: str | None) -> None:
        """Somebody else answered it, or nobody waits for the answer."""
        shown = self._waiting[0].id if self._waiting else ""
        self._waiting = [one for one in self._waiting if one.id != event_id]
        if shown != event_id:
            return
        prompt_line.leave()
        print(say("It is not asked any more."))
        if self._waiting:
            self._next()
        else:
            self._focus.agent.input.ask_again()

    def end(self) -> None:
        """The run ends: ask nothing more, no line either."""
        self._over, self._waiting = True, []
        self._focus.agent.input.put_away()

    def _typed(self, line: str | None) -> bool:
        """Take a line as the answer; None: nothing more is typed."""
        if line is None:
            self._over = True
            waiting, self._waiting = self._waiting, []
            for one in waiting:
                one.leave()
            return False
        if not self._waiting:
            return self._typed_for_card(line)
        question = self._waiting[0]
        answer = question.read(line)
        if answer is None:
            print(question.how())
            prompt_line.show("? ")
            return True
        self._waiting.pop(0)
        question.reply(*answer)
        self._next()
        return True

    def _typed_for_card(self, line: str) -> bool:
        """Answer the only open card of the ``focus`` with ``line``, if it says just that."""
        router = self._focus.agent.output_router
        cards = router.widgets.questions.open()
        said = _said_to_card(cards[0].spec, line) if len(cards) == 1 else None
        if said is None:
            return False
        action, values = said
        router.submit_reply(UIReply(cards[0].id, action, values))
        return True

    def _next(self) -> None:
        """Show the next question, if there is one."""
        self._showing = asyncio.create_task(self._show())

    async def _show(self) -> None:
        if not self._waiting:
            return
        question = self._waiting[0]
        named = question.creature is not self._focus
        await question.creature.agent.output_router.default_output.flush()
        prompt_line.leave()
        print(question.text(question.creature.name if named else ""))
        prompt_line.show("? ")


def _said_to_card(spec: dict[str, Any], line: str) -> tuple[str, dict[str, Any]] | None:
    """The action and values of an answer that is only yes, no or one of the options."""
    said = line.strip().casefold().rstrip(".)!。！")
    for option in spec.get("options") or ():
        if said in (str(option["id"]), str(option["label"]).casefold()):
            return SUBMIT, {"selected": str(option["id"])}
    if said in ("no", say_question("no")):
        return NO, {}
    if spec.get("takes_yes") and said in ("yes", say_question("yes")):
        return YES, {}
    return None


class _Question:
    """One question of ``creature`` that waits for its answer."""

    def __init__(self, creature: "Creature", event: OutputEvent) -> None:
        self.creature, self.id = creature, str(event.id or "")
        self._event, self._payload = event, event.payload or {}
        # Whether ``ask`` put it: it waits in the session, and any words answer it.
        self._stays = bool(self._payload.get("question_id"))
        options = said_options(self._payload)
        if event.type == "card":
            actions = self._payload.get("actions") or []
            options = [one for one in actions if one.get("style") != "link"]
        self._options = options

    def text(self, name: str) -> str:
        """All of it, and how to answer; ``name`` says who asks."""
        payload = self._payload
        if self._stays:
            whole = in_full(payload, say_question)
            return f"\n? {name}: {whole}\n{self.how()}"
        asked = said_prompt(payload) or payload.get("title") or self._event.type
        about = str(payload.get("detail") or payload.get("body") or "").strip("\n")
        lines = [f"\n? {f'{name}: ' if name else ''}{asked}"]
        lines += [f"  {line}" for line in about.splitlines()]
        for number, option in enumerate(self._options, 1):
            label = option.get("label") or option.get("id")
            lines.append(f"  {number}. {label}")
        return "\n".join([*lines, self.how()])

    def how(self) -> str:
        """How to answer it."""
        if self._stays and self._options:
            several = "Type a number from 1 to {n}; Enter alone: {answer}"
            return say(several, n=len(self._options), answer=say("no answer"))
        if self._stays and self._payload.get("takes_yes"):
            return how_to_answer(self._payload, say_question)
        if self._event.type == "ask_text":
            return say(
                "Type the answer; Enter alone: {answer}", answer=self._no_words()
            )
        default = self._default()
        answer = next(
            (one.get("label") for one in self._options if one.get("id") == default),
            say("no answer"),
        )
        many = "Type a number from 1 to {n}; Enter alone: {answer}"
        if self._payload.get("multi"):
            many = "Type numbers from 1 to {n}, as in 1 3; Enter alone: {answer}"
        return say(many, n=len(self._options), answer=answer)

    def _no_words(self) -> str:
        return str(self._payload.get("default") or "") or say("no answer")

    def _default(self) -> str | None:
        default = self._payload.get("default")
        return default if isinstance(default, str) else None

    def read(self, line: str) -> tuple[str, dict[str, Any]] | None:
        """The action and the values that ``line`` means; None when it means none."""
        if self._stays:
            words = (SUBMIT, {"text": line}) if line else ("cancel", {})
            return _said_to_card(self._payload, line) or words
        if self._event.type == "ask_text":
            text = line or str(self._payload.get("default") or "")
            return ("submit", {"text": text}) if text else ("cancel", {})
        if not line:
            default = self._default()
            return self._chosen([default]) if default else ("cancel", {})
        several = line.replace(",", " ").split() if self._payload.get("multi") else []
        for said in ([line], several):
            chosen = [self._named(one) for one in said]
            if chosen and all(chosen):
                return self._chosen(chosen)
        return None

    def _chosen(self, ids: list[str]) -> tuple[str, dict[str, Any]]:
        if self._event.type != "selection":
            return ids[0], {}
        return "submit", {"selected": ids if self._payload.get("multi") else ids[0]}

    def _named(self, said: str) -> str | None:
        """The option that ``said`` names by its number, its label or yes and no."""
        said = said.strip().casefold().rstrip(".)")
        ids = [str(one.get("id")) for one in self._options]
        if said.isdecimal():
            return ids[int(said) - 1] if 0 < int(said) <= len(ids) else None
        for one in self._options:
            if said in (str(one.get(key)).casefold() for key in ("id", "label")):
                return str(one.get("id"))
        meant = _YES_NO.get(said)
        return meant if meant in ids else None

    def leave(self) -> None:
        """Nobody is left who answers: that is no; one of ``ask`` stays open in the session."""
        if not self._stays:
            offered = [one.get("id") for one in self._options]
            self.reply("deny" if "deny" in offered else "cancel")

    def reply(self, action: str, values: dict[str, Any] | None = None) -> None:
        said = UIReply(event_id=self.id, action_id=action, values=values or {})
        self.creature.agent.output_router.submit_reply(said)


class _Asks(BaseOutputModule):
    """Hands the questions of one creature on; takes nothing else of its output."""

    supports_interactive = True

    def __init__(self, desk: TypedAnswers, creature: "Creature", talks: bool) -> None:
        super().__init__()
        self._desk, self._creature = desk, creature
        # Whether what the person types is a message to this creature.
        self._talks = talks
        self.router = creature.agent.output_router
        self.router.add_secondary(self)

    async def write(self, content: str) -> None:
        pass

    async def write_stream(self, chunk: str) -> None:
        pass

    async def emit(self, event: OutputEvent) -> None:
        asked = event.interactive and event.type in _ASKS and event.id
        if asked and not (self._talks and (event.payload or {}).get("question_id")):
            await self._desk.ask(_Question(self._creature, event))

    def on_supersede(self, event_id: str | None) -> None:
        self._desk.closed(event_id)


def answers_by_typing(focus: "Creature") -> bool:
    """Whether the lines typed to ``focus`` can answer questions."""
    return isinstance(focus.agent.input, CLIInput)


__all__ = ["TypedAnswers", "answers_by_typing"]
