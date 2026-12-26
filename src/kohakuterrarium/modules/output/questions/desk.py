"""The questions of one creature that the user has not answered yet."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from kohakuterrarium.core.conversation.slips import still_holds
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import (
    ANSWER_PREFIX,
    NO,
    SOURCE,
    SUBMIT,
    YES,
    answer_message,
    is_proposal,
    may_answer_hint,
    named,
    read_answer,
    short_answers,
    split_version_id,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Pair = tuple[int, int]
_OPEN = "open"


@dataclass
class OpenQuestion:
    """The newest version of a question, with the branches that show it."""

    id: str
    spec: dict[str, Any]
    kind: str
    pairs: set[Pair] = field(default_factory=set)
    asked_at: float = 0.0

    @property
    def question_id(self) -> str:
        return split_version_id(self.id)[0]


def _choices(question: OpenQuestion) -> dict[str, Any]:
    """What its row says of how it can be answered without its card."""
    choices = short_answers(question.id, question.spec)
    return {} if choices is None else {"choices": choices}


@dataclass
class Granted:
    """One call the user allowed with a yes, until it is made.

    It is the entry ``index`` of the ``of`` calls that came with ``version`` of a question.
    """

    version: str
    index: int
    of: int
    entry: dict[str, Any]
    pairs: list[Pair]


class QuestionDesk:
    """Know what is open, take each answer once and bring it to the creature."""

    def __init__(self, widgets: Any) -> None:
        self._widgets = widgets
        self._asked_at: dict[str, float] = {}
        # Those asked here whose row may not be on disk yet.
        self._recent: dict[str, OpenQuestion] = {}
        self._answered: dict[str, OpenQuestion] = {}
        # The newest version put here of each question, by question id.
        self._newest: dict[str, OpenQuestion] = {}
        self._granted: list[Granted] = []
        # What managers said to a version, ``{"by", "text"}`` each.
        self._said: dict[str, list[dict[str, str]]] = {}
        self._tasks: set[asyncio.Task] = set()
        self._any_open = False
        # Those it stood still for when its server went; it does nothing else since.
        self._stood_at: set[str] = set()
        # Whether the session held no open question when it was attached.
        self._began_clear = False
        # What a list of all sessions shows of the open ones, as last looked at.
        self.listed: list[dict[str, Any]] = []
        self._noted: Any = None
        # Whether its last question came back to it, to be asked better.
        self.sent_back = False
        # Gives the creature a message under an id; set by who hosts it.
        self.deliver: Callable[[str, str], Any] = self._inject
        # Hears how a question was answered, by the action; None when that is taken back.
        self.on_answer: Callable[[OpenQuestion, str | None], None] | None = None
        # Whether the asker sits outside KT and reads messages only, no slips.
        self.outside = False
        # How it says that words of the user answered the question ``{id}``.
        self.closes_with = "call `ask` with `id` and `close`"

    @property
    def _agent(self) -> Any:
        return self._widgets.agent

    def opened(self, event: OutputEvent) -> None:
        """Note a version that was put to the user."""
        if event.id in self._recent:
            return
        pair = self._pair()
        question = OpenQuestion(
            event.id, dict(event.payload), event.type, {pair} if pair else set()
        )
        self._recent[event.id] = self._newest[question.question_id] = question
        self._asked_at.setdefault(event.id, time.time())
        self.look()

    def open(self) -> list[OpenQuestion]:
        """What is open on the branch the creature is on, oldest first."""
        found = {one.id: one for one in self._saved()}
        for version, one in self._recent.items():
            found.setdefault(version, one)
        closed = self._widgets.closed_interactions
        live = self._live_pairs()
        return [
            one
            for version, one in found.items()
            if version not in closed and (not one.pairs or one.pairs & live)
        ]

    def open_events(self) -> list[OutputEvent]:
        """The open questions as they were put, for a client that comes later.

        One ``inherited`` with a fork is listed with the session it was asked in.
        """
        return [
            OutputEvent(
                type=one.kind,
                id=one.id,
                interactive=True,
                payload={
                    **self._spec_of(one),
                    "wait": self._waits(one.id),
                    "asked_at": self._time_of(one),
                    **({} if self._is_own(one) else {"inherited": True}),
                },
            )
            for one in (self.open() if self._any_open else ())
        ]

    def own(self) -> list[OpenQuestion]:
        """What is open and was asked in this session, not in the one it was forked from."""
        return [one for one in self.open() if self._is_own(one)] if self.listed else []

    def _spec_of(self, question: OpenQuestion) -> dict[str, Any]:
        """All its card shows, with what managers said to it."""
        said = self._said.get(question.id)
        return {**question.spec, "said": said} if said else question.spec

    def _is_own(self, question: OpenQuestion) -> bool:
        store = getattr(self._agent, "session_store", None)
        read = getattr(store, "forked_at", None)
        return read is None or self._time_of(question) >= read()

    def _time_of(self, question: OpenQuestion) -> float:
        return self._asked_at.get(question.id) or question.asked_at

    def begin(self, clear: bool) -> None:
        """Take over the session just attached; ``clear`` when nothing in it is open."""
        self._began_clear = clear
        store = getattr(self._agent, "session_store", None)
        if not clear and hasattr(store, "open_questions_noted"):
            noted = store.open_questions_noted().get(self._agent.config.name, ())
            self._said |= {row["id"]: row["said"] for row in noted if row.get("said")}
        if self._granted:
            self._keep_grants()
        elif hasattr(store, "granted_calls"):
            rows = store.granted_calls(self._agent.config.name)
            self._granted = [Granted(**row) for row in rows]
        self.look()

    def look(self) -> None:
        """Read again what is open, and keep it where lists of sessions find it."""
        found = self.open()
        self._any_open = bool(found)
        self.listed = [
            {
                "id": one.id,
                "text": str(one.spec.get("title") or ""),
                "wait": self._waits(one.id),
                "asked_at": self._time_of(one),
                **({"for_user": True} if is_proposal(one.spec) else {}),
                **_choices(one),
                **({"said": self._said[one.id]} if one.id in self._said else {}),
            }
            for one in found
            if self._is_own(one)
        ]
        store = getattr(self._agent, "session_store", None)
        rows = [(row["id"], len(row.get("said", ()))) for row in self.listed]
        noted = (id(store), rows)
        if noted == self._noted or not hasattr(store, "note_open_questions"):
            return
        name = self._agent.config.name
        store.submit(store.note_open_questions, name, list(self.listed))
        self._noted = noted

    def _waits(self, version: str) -> bool:
        """Whether the creature stands still until it is answered."""
        reply = self._widgets.pending_replies.get(version)
        return version in self._stood_at or (reply is not None and not reply.done())

    def stood_still_since(self, turn_began: float) -> None:
        """Know the questions that the turn cut off by a restart stood still for."""
        self._stood_at = {
            one.id
            for one in self.own()
            if one.spec.get("wait") and self._time_of(one) >= turn_began
        }
        self.look()

    def goes_on(self) -> None:
        """A turn began: its creature stands still no more for what is open."""
        if not self._stood_at:
            return
        left = {one.id for one in self.open()} & self._stood_at
        self._stood_at = set()
        for version in left:
            self._keep(self._widgets.stop_waiting(version))
        self.look()

    def find(self, any_id: str) -> OpenQuestion | None:
        """An open question by its id or that of its newest version."""
        return next(
            (one for one in self.open() if any_id in (one.id, one.question_id)), None
        )

    async def last(self, any_id: str) -> OpenQuestion | None:
        """The newest version of a question, open or answered, by either of its ids."""
        if (found := self.find(any_id)) is not None:
            return found
        question_id = (split_version_id(any_id) or (any_id,))[0]
        if question_id in self._newest:
            return self._newest[question_id]
        store = getattr(self._agent, "session_store", None)
        if split_version_id(f"{question_id}-1") is None or store is None:
            return None
        name = self._agent.config.name
        row = await store.run(store.last_question_row, name, f"{question_id}-")
        return _question(row) if row else None

    def answer(self, reply: UIReply) -> str:
        """Take an answer that no call waits for: ``accepted``, ``superseded``, ``unknown``."""
        question = self.find(reply.event_id)
        if question is None:
            return "unknown"
        if question.id != reply.event_id:
            return "superseded"
        answer = read_answer(question.spec, reply.action_id, reply.values)
        self._widgets.close_legacy(
            question.id,
            "replied",
            action_id=reply.action_id,
            values=reply.values,
            by=reply.user,
        )
        self.note_answer(question, reply)
        message = answer_message(question.id, question.spec, answer, reply.user or "")
        bare_no = answer.kind == NO and not (answer.text or answer.remarks)
        if bare_no and not self.outside and question.id not in self._stood_at:
            self._agent.add_slip(
                message,
                source=SOURCE,
                key=question.question_id,
                in_summary=True,
                lasting=True,
            )
        else:
            self._answered[question.id] = question
            self.deliver(message, f"{ANSWER_PREFIX}{question.id}")
        return "accepted"

    def remark(self, version: str, text: str, by: str) -> bool:
        """Keep what a manager says to an open question on its card; False if it is over."""
        question = self.find(version)
        if question is None:
            return False
        said = [*self._said.get(question.id, ()), {"by": by, "text": text}]
        self._said[question.id] = said
        self._keep(self._widgets.show_state(question.id, said=said))
        self.look()
        return True

    def note_answer(self, question: OpenQuestion, reply: UIReply) -> None:
        """Let the calls of a pressed yes run once each, those of an older one no more."""
        self._over(question)
        self._tell_answer(question, reply.action_id)
        if reply.action_id == YES:
            entries, pairs = question.spec.get("then") or (), sorted(question.pairs)
            self._granted += [
                Granted(question.id, index, len(entries), entry, pairs)
                for index, entry in enumerate(entries)
            ]
            self._keep_grants()

    def _tell_answer(self, question: OpenQuestion, action_id: str | None) -> None:
        if self.on_answer is None:
            return
        try:
            self.on_answer(question, action_id)
        except Exception as exc:  # noqa: BLE001 - the answer itself has arrived
            logger.warning("Nobody else was told of an answer", error=str(exc))

    def settle(self, question: OpenQuestion, said: str) -> None:
        """End a question that was answered in the conversation."""
        if self.find(question.id) is None:
            return
        self._widgets.close_legacy(question.id, "settled", values={"text": said})
        self._over(question)

    def replaced(self, question: OpenQuestion) -> None:
        """End a version, unless it was answered, because the creature asks a newer one."""
        if self.find(question.id) is None:
            return
        self._widgets.close_legacy(question.id, "replaced")
        self._over(question)

    def cancel_all(self) -> None:
        """End what is open: nobody is left who would read an answer."""
        for question in self.own():
            self._widgets.close_legacy(question.id, "cancelled")
            self._over(question)

    def taken_back(self, input_id: str) -> None:
        """The user took an answer back before the creature read it: ask again."""
        question = self._answered.pop(input_id.removeprefix(ANSWER_PREFIX), None)
        if question is None:
            return
        self._void(question.question_id)
        self._tell_answer(question, None)
        self._widgets.closed_interactions.pop(question.id, None)
        self._recent[question.id] = question
        event = OutputEvent(
            type=question.kind,
            id=question.id,
            interactive=True,
            payload={**self._spec_of(question), "wait": False},
        )
        self._keep(self._widgets.show_again(event))

    def take_grant(self, tool: str, call: str, cwd: str) -> bool:
        """Whether the user allowed exactly this call with a yes; it counts once.

        ``call`` is its :func:`~.calls.call_key`.
        """
        live = self._live_pairs()
        for granted in self._granted:
            entry, pairs = granted.entry, {tuple(pair) for pair in granted.pairs}
            if (entry["tool"], entry["call"]) != (tool, call):
                continue
            if entry.get("cwd", cwd) != cwd or (pairs and not pairs & live):
                continue
            self._granted.remove(granted)
            self._keep_grants()
            version = granted.version
            left = {one.index for one in self._granted if one.version == version}
            done = [index for index in range(granted.of) if index not in left]
            self._keep(self._widgets.show_state(version, done=done))
            return True
        return False

    def hear(self, content: Any, input_id: str = "") -> bool:
        """Take a typed message for the answer a call waits for, if one does.

        It is not when something else, like a permission, waits too.
        """
        replies = self._widgets.pending_replies.copy().items()
        waiting = [event_id for event_id, reply in replies if not reply.done()]
        text = content if isinstance(content, str) else _only_text(content)
        if not text or not waiting or self._widgets.registry.waiting():
            return False
        if any(split_version_id(event_id) is None for event_id in waiting):
            return False
        said = UIReply(waiting[0], SUBMIT, {"text": text}, input_id=input_id)
        return self._widgets.submit_legacy_reply(said)[0]

    def note_message(self) -> None:
        """Beside a message of the user, name the open questions it may answer.

        A creature reads it once, as long as its context still has it.
        """
        found = self.open()
        if not found:
            return
        asked = [named(one.id, one.spec) for one in found]
        text = may_answer_hint(asked, self.closes_with)
        messages = self._agent.controller.conversation.get_messages()
        if self.outside or not still_holds(messages, SOURCE, text):
            self._agent.add_slip(text, source=SOURCE, key=_OPEN)

    def reminders(self, held: Callable[[str], bool]) -> list[Slip]:
        """A slip about the open questions the creature's context does not hold."""
        lost = [one for one in self.open() if not held(one.question_id)]
        if not lost or self.outside:
            return []
        names = "\n".join(f"- {named(one.id, one.spec)}" for one in lost)
        text = f"[Your open questions to the user:\n{names}]"
        return [Slip(text, SOURCE, "all", in_summary=True)]

    def _over(self, question: OpenQuestion) -> None:
        self._recent.pop(question.id, None)
        self._void(question.question_id)
        self.look()

    def _void(self, question_id: str) -> None:
        kept = [
            one
            for one in self._granted
            if split_version_id(one.version)[0] != question_id
        ]
        if len(kept) < len(self._granted):
            self._granted = kept
            self._keep_grants()

    def _keep_grants(self) -> None:
        """Have the session know what is allowed, for when KT is started again."""
        store = getattr(self._agent, "session_store", None)
        if hasattr(store, "note_granted_calls"):
            rows = [asdict(one) for one in self._granted]
            store.submit(store.note_granted_calls, self._agent.config.name, rows)

    def _saved(self) -> list[OpenQuestion]:
        if self._began_clear and not self._recent:
            return []
        agent = self._agent
        store = getattr(agent, "session_store", None) if agent else None
        read = getattr(store, "open_question_rows", None)
        if read is None:
            return []
        return [
            _question(event, {(turn, branch) for turn, branch in places})
            for event, places in read(agent.config.name)
            if split_version_id(event.get("widget_id"))
        ]

    def _live_pairs(self) -> set[Pair]:
        read = getattr(self._agent, "_live_pairs", None)
        return read() if read is not None else set()

    def _pair(self) -> Pair | None:
        read = getattr(self._agent, "_slip_pair", None)
        return read() if read is not None else None

    def _inject(self, message: str, input_id: str) -> None:
        self._keep(
            self._agent.inject_input(message, source=SOURCE, pending_id=input_id)
        )

    def _keep(self, work: Any) -> None:
        task = asyncio.get_running_loop().create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._ended)

    def _ended(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            logger.warning("An answer did not arrive", error=str(error))


def _question(event: dict[str, Any], pairs: set[Pair] | None = None) -> OpenQuestion:
    """The version that a row of the session put."""
    return OpenQuestion(
        event["widget_id"],
        dict(event.get("spec") or {}),
        str(event.get("renderer") or "").removeprefix("kt."),
        pairs or set(),
        float(event.get("ts") or 0),
    )


def _only_text(content: Any) -> str:
    """The text of a message of nothing but text, else ""."""
    parts = content if isinstance(content, list) else []
    if any(not isinstance(part, TextPart) for part in parts):
        return ""
    return "\n".join(part.text for part in parts)


__all__ = ["Granted", "OpenQuestion", "QuestionDesk"]
