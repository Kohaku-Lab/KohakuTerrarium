"""One version of a question of ``ask``, the answers to it, and their words."""

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.calls import SHELL

# Every version is a widget of its own; its id is the question's and a number.
_VERSION_ID = re.compile(r"(q_[0-9a-f]{6})-(\d+)")
_ADDRESS = re.compile(r'\[answer to q_[0-9a-f]{6} "[^\n]*?"(?: from [^\n\]]*)?\] ')
_PICKED = re.compile(r'\Apicked "([^\n]*)"(?=\n|$)')
# What follows a pressed yes to a card with calls: alone, and with words or remarks.
_RUNS = (
    ". Now make each call you listed as a call of its own, word for word: only so they "
    "run without asking again. A look at the result is a further call.",
    ", with what is said below. Do that first; then make each call you listed that "
    "still fits as a call of its own, word for word: only so they run without asking "
    "again. A look at the result is a further call.",
)
_RUN_THEM = (
    ". Now run the commands you listed, just as they stand on the card.",
    ", with what is said below. Do that first; then run the commands you listed.",
)
# As sessions of earlier versions hold them.
_FORMER = (
    ". The calls you listed run without asking again.",
    ", with what is said below. Do that first; then the calls you listed run without "
    "asking again.",
)
_ORDERS = (*_RUNS, *_RUN_THEM, *_FORMER)
YES = "yes"
NOT_NOW = "no, or not now"
NO = "no"
SUBMIT = "submit"
# Source of the slips about questions.
SOURCE = "ask"
# The answer of a version is sent under this and the version's id.
ANSWER_PREFIX = "answer_"
MAX_TITLE = 200


def new_question_id() -> str:
    return f"q_{secrets.token_hex(3)}"


def version_id(question_id: str, number: int) -> str:
    return f"{question_id}-{number}"


def split_version_id(widget_id: Any) -> tuple[str, int] | None:
    """The question and the number of a version, None for any other widget."""
    found = _VERSION_ID.fullmatch(widget_id) if isinstance(widget_id, str) else None
    return (found[1], int(found[2])) if found else None


def is_question_id(name: str) -> bool:
    """Whether ``name`` is the id of a question or of one version of it."""
    return split_version_id(name) is not None or (
        split_version_id(version_id(name, 1)) is not None
    )


def named_question(args: dict[str, Any]) -> tuple[str, str | None]:
    """The question a call of ``ask`` names, and what ends it, None if it goes on.

    An id given as ``close`` names the question itself and ends it without words.
    """
    asked = str(args.get("id") or "").strip()
    close = str(args.get("close") or "").strip()
    if is_question_id(close) and asked in ("", close):
        return close, ""
    return asked, close or None


def is_proposal(spec: dict[str, Any]) -> bool:
    """Whether something is handed in for a yes, which only the user gives."""
    handed_in = spec.get("yes") or spec.get("then") or spec.get("show")
    return bool(handed_in) and not spec.get("options")


def short_answers(widget_id: str, spec: dict[str, Any]) -> list[dict[str, str]] | None:
    """The options of a question that is answered without seeing its card, none for one
    that wants words; None for work handed in and for what no `ask` put."""
    if split_version_id(widget_id) is None or is_proposal(spec):
        return None
    options = spec.get("options") or ()
    return [{"id": str(one["id"]), "label": str(one["label"])} for one in options]


def takes_yes(spec: dict[str, Any]) -> bool:
    """Whether a plain yes answers it."""
    return is_proposal(spec) or not (spec.get("options") or spec.get("wait"))


@dataclass(frozen=True)
class Answer:
    """What the user said to one version; ``kind`` is yes, no, option or text."""

    kind: str
    text: str = ""
    options: tuple[str, ...] = field(default=())
    # Whether the button of the card was pressed; words are never a yes to calls.
    pressed: bool = False
    remarks: tuple[dict[str, str], ...] = field(default=())


def read_answer(
    spec: dict[str, Any], action_id: str, values: dict[str, Any] | None
) -> Answer:
    """What a reply of any client means for the question ``spec``."""
    values = values or {}
    text = str(values.get("text") or "").strip()
    remarks = tuple(_remarks(values.get("remarks")))
    if action_id in (YES, NO):
        return Answer(action_id, text, pressed=True, remarks=remarks)
    chosen = values.get("selected")
    chosen = chosen if isinstance(chosen, list) else [chosen] if chosen else []
    if not chosen and action_id not in (SUBMIT, "cancel"):
        chosen = [action_id]
    names = {str(one["id"]): one["label"] for one in spec.get("options") or ()}
    if not chosen and (typed := _typed_choice(names, text)):
        chosen, text = [typed], ""
    picked = tuple(names[str(one)] for one in chosen if str(one) in names)
    if picked:
        return Answer("option", text, options=picked, remarks=remarks)
    if text or remarks:
        return Answer("text", text, remarks=remarks)
    return Answer(NO)


def _typed_choice(names: dict[str, str], text: str) -> str:
    """The option that ``text`` names by its number or its label, else ""."""
    said = text.casefold().rstrip(".)")
    return next(
        (one for one, label in names.items() if said in (one, label.casefold())), ""
    )


def _remarks(raw: Any) -> list[dict[str, str]]:
    found = []
    for one in raw if isinstance(raw, list) else ():
        if isinstance(one, dict) and str(one.get("text") or "").strip():
            place = str(one.get("place") or "").strip()
            found.append({"place": place, "text": str(one["text"]).strip()})
    return found


def answer_words(answer: Answer) -> str:
    """The answer as the creature reads it."""
    match answer.kind:
        case "yes":
            said = YES
        case "no":
            said = NOT_NOW
        case "option":
            said = f'picked "{", ".join(answer.options)}"'
        case _:
            said = ""
    parts = [part for part in (said, answer.text) if part]
    # Without numbers: those are the options.
    for remark in answer.remarks:
        place = f"{remark['place']}: " if remark["place"] else ""
        parts.append(f"- {place}{remark['text']}")
    return "\n".join(parts)


def named(widget_id: str, spec: dict[str, Any]) -> str:
    """How the creature reads which of its questions is meant."""
    question = split_version_id(widget_id)
    return f'{question[0] if question else widget_id} "{spec.get("title") or ""}"'


def may_answer_hint(asked: list[str], closes_with: str) -> str:
    """Tells beside words of the user which open questions, :func:`named`, they may answer."""
    if len(asked) == 1:
        how = closes_with.format(id=asked[0].partition(" ")[0])
        return f"[Your question {asked[0]} is open. If this answers it, {how}]"
    names = "\n".join(f"- {one}" for one in asked)
    how = closes_with.format(id="<its id>")
    return f"[These questions of yours are open. For each one this answers, {how}\n{names}]"


def answer_message(
    widget_id: str, spec: dict[str, Any], answer: Answer, by: str = ""
) -> str:
    """The message that brings an answer nobody waits for any more."""
    head = f"[answer to {named(widget_id, spec)}{f' from {by}' if by else ''}]"
    return f"{head} {told(spec, answer)}"


def told(spec: dict[str, Any], answer: Answer) -> str:
    """The answer with what a pressed yes does to the calls of ``spec``."""
    words = answer_words(answer)
    if not (answer.kind == YES and answer.pressed and spec.get("then")):
        return words
    more = words.removeprefix(YES)
    orders = _RUN_THEM if spec.get("outside") else _RUNS
    return f"{YES}{orders[bool(more)]}{more}"


def _plain(sentence: str, **values: Any) -> str:
    return sentence.format(**values) if values else sentence


def calls_to_read(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """The calls of a yes that the user reads on the card: every command, and the calls of
    other tools when no sentence says what the yes does."""
    calls = spec.get("then") or []
    if not spec.get("yes"):
        return list(calls)
    return [one for one in calls if one.get("tool", SHELL) == SHELL]


def as_text(
    spec: dict[str, Any],
    say: Callable[..., str] = _plain,
    *,
    every_call: bool = False,
) -> str:
    """The question for a client that draws only text; ``say`` translates. With
    ``every_call`` also the calls that its sentence of the yes stands for."""
    parts = [spec["title"]]
    if spec.get("text"):
        parts += ["", spec["text"]]
    if shown := [_shown_line(one) for one in spec.get("show") or ()]:
        parts += ["", *shown]
    if spec.get("yes"):
        parts.append(say("Yes means: {what}", what=spec["yes"]))
    if spec.get("undo"):
        parts.append(say("To undo: {how}", how=spec["undo"]))
    if spec.get("until"):
        parts.append(say("Until: {when}", when=spec["until"]))
    if calls := (spec.get("then") if every_call else calls_to_read(spec)):
        again = "After a yes, without asking again:"
        after = "After a yes, in its own program:" if spec.get("outside") else again
        parts += [say(after), *_indented(calls)]
    if spec.get("then") and spec.get("at"):
        place = f"{spec['at']}:{spec.get('at_folder', '')}"
        parts.append(say("It runs on {place}", place=place))
    if spec.get("ran"):
        lines = ran_lines(spec, say("failed"))
        parts += [say("It ran:"), *(f"  {one}" for one in lines)]
    parts += [
        say("{who} says: {text}", who=one["by"], text=one["text"])
        for one in spec.get("said") or ()
    ]
    return "\n".join(parts)


def ran_lines(spec: dict[str, Any], failed: str = "failed") -> list[str]:
    """The commands it says it ran, marked with how the recorded run ended."""
    ran = spec.get("ran") or []
    ways = {True: ("✓ ", ""), False: ("✗ ", f"  ({failed})"), None: ("", "")}
    marks = [ways[one] for one in spec.get("ran_worked") or [None] * len(ran)]
    return [f"{mark}{one}{note}" for (mark, note), one in zip(marks, ran)]


def without_address(text: str) -> str:
    """The words of an answer message as a list shows them; other text unchanged.

    A picked option is its label alone.
    """
    if (found := _ADDRESS.match(text)) is None:
        return text
    return _PICKED.sub(r"\1", without_orders(text[found.end() :]))


def without_orders(said: str) -> str:
    """An answer without what tells the creature to run its calls."""
    order = next((one for one in _ORDERS if said.startswith(f"{YES}{one}")), "")
    return said.replace(order, "", 1)


def in_full(
    spec: dict[str, Any],
    say: Callable[..., str] = _plain,
    *,
    every_call: bool = False,
) -> str:
    """The question with its numbered options, for a place that has no buttons."""
    lines = [as_text(spec, say, every_call=every_call)]
    for option in spec.get("options") or ():
        lines.append(_option_line(option))
        lines += [f"   {_shown_line(one)}" for one in option.get("show") or ()]
    return "\n".join(lines)


def how_to_answer(spec: dict[str, Any], say: Callable[..., str] = _plain) -> str:
    """What to type, for a place that has no buttons."""
    if spec.get("options"):
        return say("(Type a number, or your own words.)")
    if spec.get("takes_yes"):
        return say(
            "(Type {yes}, {no}, or what should be different.)",
            yes=say("yes"),
            no=say("no"),
        )
    return say("(Write your answer, now or later.)")


def in_short(spec: dict[str, Any]) -> str:
    """The question as a message tells of it; what it shows and runs is on the card."""
    parts = [f"{spec['title']}\n\n{spec.get('text') or ''}".strip()]
    if options := spec.get("options"):
        parts.append("\n".join(map(_option_line, options)))
    return "\n\n".join(parts)


def _option_line(option: dict[str, Any]) -> str:
    note = option.get("description")
    return f"{option['id']}. {option['label']}{f' - {note}' if note else ''}"


def as_card(event: OutputEvent, say: Callable[..., str] = _plain) -> OutputEvent | None:
    """A question nobody stands still for, as a card without buttons, else None."""
    spec = event.payload or {}
    if not spec.get("question_id") or spec.get("wait"):
        return None
    title, _, body = in_full(spec, say).partition("\n")
    body = f"{body.strip()}\n\n{how_to_answer(spec, say)}".strip()
    return OutputEvent(type="card", payload={"title": title, "body": body})


def left_open(event: OutputEvent) -> bool:
    """Whether a widget update tells that nobody waits for the answer any more."""
    patched = event.type == "widget" and event.update_target is not None
    return patched and bool((event.payload or {}).get("left_open"))


def _indented(entries: list[dict[str, Any]]) -> list[str]:
    return [f"  {line}" for one in entries for line in one["shown"].splitlines()]


def _shown_line(one: dict[str, Any]) -> str:
    match one["kind"]:
        case "pearl":
            return f'- {one["title"]} (Pearl {one["pearl_id"]})'
        case "link":
            return f'- {one["url"]}'
        case _:
            command = (one.get("git") or {}).get("command")
            return f'- {one["name"]}{f"  ({command})" if command else ""}'


__all__ = [
    "NOT_NOW",
    "ANSWER_PREFIX",
    "MAX_TITLE",
    "NO",
    "SOURCE",
    "SUBMIT",
    "YES",
    "Answer",
    "answer_message",
    "as_card",
    "as_text",
    "calls_to_read",
    "how_to_answer",
    "in_full",
    "is_proposal",
    "is_question_id",
    "left_open",
    "may_answer_hint",
    "named",
    "named_question",
    "new_question_id",
    "ran_lines",
    "read_answer",
    "split_version_id",
    "takes_yes",
    "told",
    "version_id",
    "without_address",
    "without_orders",
]
