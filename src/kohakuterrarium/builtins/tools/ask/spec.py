"""A question of ``ask`` as every client gets it, made from the words of who asks."""

import contextlib
import json
import re
from collections.abc import Callable
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.arguments import (
    describe_args,
    shown_args,
)
from kohakuterrarium.builtins.tools.arguments import bool_arg
from kohakuterrarium.builtins.tools.ask.shown import (
    Shelf,
    is_diff,
    path_of,
    shown_items,
)
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.tools.settle import settled_call
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.calls import MAX_CALLS, read_call
from kohakuterrarium.modules.output.questions.desk import OpenQuestion
from kohakuterrarium.modules.output.questions.model import (
    MAX_TITLE,
    as_text,
    is_proposal,
    new_question_id,
    split_version_id,
    takes_yes,
    version_id,
)
from kohakuterrarium.parsing import ToolCallEvent

# From here on only the first sentence of a title is one.
LONG_TITLE = 100
_FIRST_SENTENCE = re.compile(rf".{{8,{MAX_TITLE - 1}}}?(?:[?!.](?=\s)|[？！。])")
_TEXTS = ("text", "yes", "undo", "until")
_SAID = ("title", "text", "yes")


async def question_event(
    args: dict[str, Any],
    former: OpenQuestion | None,
    shelf: Shelf,
    *,
    outside: bool = False,
) -> OutputEvent:
    """A new question, or the version after ``former``, ready to be put to the user.

    ``outside`` says that the asker runs its commands itself, in a program of its own.
    Raises ``ValueError`` with a reason for the asker.
    """
    question_id, number = new_question_id(), 1
    if former is not None:
        question_id, number = former.question_id, split_version_id(former.id)[1] + 1
        if not (args.get("yes") or args.get("then")):
            args = args | {"yes": former.spec.get("yes")}
    title, more = _title(args)
    if more:
        args = args | {"text": f"{more}\n\n{args.get('text') or ''}"}
    spec = await _spec(args, shelf, question_id, number)
    spec["title"] = title or (former.spec["title"] if former else "")
    if outside:
        spec["outside"] = True
    spec["prompt"] = as_text(spec)
    return OutputEvent(
        type="selection" if spec.get("options") else "ask_text",
        interactive=True,
        id=version_id(question_id, number),
        payload=spec,
    )


_GIT_WORDS = re.compile(
    r"\b(?:un)?(?:commit|merg|push)\w*"
    r"|提交|合併|合并|推送|コミット|マージ|プッシュ|커밋|병합|푸시",
    re.IGNORECASE,
)


# A note that asks for words beside the choice, such as "say in a remark who pays".
_ASKS_WORDS = re.compile(
    r"\b(?:say|tell|write|add|give|name|put|state|leave|enter)\b[^.;\n]{0,60}"
    r"\b(?:remarks?|comments?|in (?:your own )?words|in the (?:text )?(?:field|box))\b"
    r"|\b(?:remark|comment)[^.;\n]{0,30}\b(?:say|tell|who|which|what|how)\b"
    r"|(?:備註|备注|附註|附注|留言|註明|注明)"
    r"|コメント(?:に|で|欄)|備考|ひとこと"
    r"|(?:의견|메모|비고|댓글)(?:에|란|으로|로)"
    r"|\b(?:Bemerkung|Anmerkung|Kommentar)\b",
    re.IGNORECASE,
)


def left_out(args: dict[str, Any]) -> str:
    """What the asker may have forgotten in the work it hands in, "" for nothing.

    It shows a diff or speaks of a commit, a merge or a push, and lists no command.
    """
    show, options = _entries(args.get("show")), _entries(args.get("options"))
    handed_in = args.get("yes") and not options
    if not handed_in or _entries(args.get("then")):
        return ""
    if args.get("then") is None and any(map(is_diff, show)):
        # That is refused with a reason of its own.
        return ""
    says = any(_GIT_WORDS.search(str(args.get(name) or "")) for name in _SAID)
    if not says and not any(map(is_diff, show)):
        return ""
    return (
        "Not shown yet: a yes to this runs nothing, since `then` lists no command. "
        "Ask again with the commands that commit and merge the work, or as it is if "
        "the user does that."
    )


def shown_as(args: dict[str, Any], spec: dict[str, Any]) -> str:
    """What the card of ``spec`` has or lacks beside what was asked for, "" for nothing."""
    if spec.get("options"):
        own = any(one.get("show") for one in spec["options"])
        if not (args.get("yes") or (spec.get("show") and not own)):
            return ""
        left = " and `yes` is left out" if args.get("yes") else ""
        return (
            f"It has your options to pick from{left}: there is no Yes on it. If they "
            "say to do it or not, ask again with this id and without `options`."
        )
    if is_proposal(spec) and not (spec.get("yes") or spec.get("then")):
        return "It has a plain Yes and No; a yes runs nothing by itself."
    return ""


def title_of(args: dict[str, Any]) -> str:
    """The question in one line, "" when none was given."""
    return _title(args)[0]


def _title(args: dict[str, Any]) -> tuple[str, str]:
    """The title, and what of a long one belongs into the text below it."""
    raw = args.get("title") or args.get("question") or args.get("body")
    line = " ".join(str(raw or "").split())
    if len(line) <= LONG_TITLE:
        return line, ""
    if first := _FIRST_SENTENCE.match(line):
        return first[0], line[first.end() :].strip()
    cut = line[:MAX_TITLE]
    return cut, line if cut != line else ""


async def _spec(
    args: dict[str, Any], shelf: Shelf, question_id: str, number: int
) -> dict[str, Any]:
    folder = bool_arg(args, "folder")
    options = await _options(args.get("options"), shelf, question_id)
    if len(options) == 1 and not folder:
        raise ValueError("one option is no choice: leave `options` out, a yes is there")
    then = _calls(args.get("then"), shelf)
    if then and options:
        raise ValueError(
            "`then` runs after a yes, and picking an option is no yes. If the options "
            "say to do it or not, leave them out: the card has Yes and No"
        )
    spec: dict[str, Any] = {
        "question_id": question_id,
        "number": number,
        # A sub-agent is gone before a message could reach it.
        "wait": bool_arg(args, "wait") or bool(getattr(shelf.context, "subagent", "")),
        "multiline": True,
        "placeholder": str(args.get("placeholder") or ""),
        **{
            name: text for name in _TEXTS if (text := str(args.get(name) or "").strip())
        },
    }
    if folder:
        spec["folder"] = True
    shown = _entries(args.get("show"))
    if not options and args.get("then") is None and any(map(is_diff, shown)):
        raise ValueError(
            "`then` is missing: the commands that bring this change in after a yes, "
            "commit and merge; none runs before it"
        )
    if show := await shown_items(shown, shelf, question_id):
        spec["show"] = show
    if options:
        spec["options"] = options
        # Picking one is the answer.
        spec.pop("yes", None)
    if then:
        spec["then"] = then
        if (hands := hands_of(shelf.agent)) is not None:
            spec |= {"at": hands.place.label, "at_folder": hands.folder}
    if ran := [str(one) for one in _entries(args.get("ran"))]:
        spec["ran"] = ran
        spec["ran_worked"] = await _which_worked(ran, shelf.agent)
    spec["takes_yes"] = takes_yes(spec)
    return spec


async def _which_worked(ran: list[str], agent: Any) -> list[bool | None]:
    """Whether the recorded run of each command worked, None where there is none."""
    store = getattr(agent, "session_store", None)
    if not hasattr(store, "runs_worked"):
        return [None] * len(ran)
    return await store.run(store.runs_worked, agent.config.name, ran)


async def _options(raw: Any, shelf: Shelf, question_id: str) -> list[dict[str, Any]]:
    found = []
    for number, one in enumerate(_entries(raw), 1):
        one = one if isinstance(one, dict) else {"name": one}
        name = _line(one.get("name") or one.get("label"))
        if not name:
            raise ValueError("Every option needs a `name`")
        option = {"id": str(number), "label": name}
        if note := str(one.get("note") or one.get("description") or "").strip():
            option["description"] = note
        if remark := _remark(one.get("remark"), note):
            option["remark"] = remark
        if show := await shown_items(_entries(one.get("show")), shelf, question_id):
            option["show"] = show
        found.append(option)
    return found


def _remark(raw: Any, note: str) -> str:
    """What the user should say in words with an option, "" for nothing."""
    if isinstance(raw, str) and raw.strip().lower() not in ("true", "false"):
        return _line(raw)
    if raw is False or str(raw).lower() == "false":
        return ""
    return _line(note) if raw or _ASKS_WORDS.search(note) else ""


def _calls(raw: Any, shelf: Shelf) -> list[dict[str, str]]:
    entries = _entries(raw)
    if len(entries) > MAX_CALLS:
        raise ValueError(f"`then` takes up to {MAX_CALLS} calls")
    registry = getattr(shelf.agent, "registry", None)

    def current_call(name: str, args: dict[str, Any]) -> tuple[str, dict] | None:
        if registry is not None and registry.get_tool(name) is None:
            # Claude Code calls it mcp__kt__NAME.
            name = name.rpartition("__")[2]
        if registry is None or registry.get_tool(name) is None:
            return None
        # As the call itself will arrive, which is compared with this one.
        call = settled_call(
            ToolCallEvent(name, args), registry, shelf.context.working_dir
        )
        if call.fault:
            raise ValueError(f"`then`: {call.fault}")
        return call.name, call.args

    cwd = str(getattr(shelf.context, "working_dir", "") or "")
    return [
        read_call(
            _written(one, current_call),
            cwd,
            current_call,
            lambda args: describe_args(shown_args(args)),
        )
        for one in entries
    ]


def _written(entry: Any, is_call: Callable[[str, dict[str, Any]], Any]) -> str:
    """An entry of ``then`` as text, also when it is given as an object.

    Raises ``ValueError`` for an object that is no whole call of a tool there is.
    """
    if isinstance(entry, str):
        return entry
    rest = dict(entry) if isinstance(entry, dict) else {}
    if rest.keys() == {"command"} and isinstance(rest["command"], str):
        return rest["command"]
    tool = rest.pop("tool", None) or rest.pop("name", None)
    if inner := rest.keys() & {"args", "arguments"}:
        args = rest.pop(inner.pop())
        # What stands beside the arguments would be lost.
        args = None if rest else args
    else:
        args = rest
    if isinstance(args, str):
        with contextlib.suppress(ValueError):
            args = json.loads(args)
    if isinstance(tool, str) and isinstance(args, dict) and is_call(tool, args):
        return f"{tool} {json.dumps(args)}"
    raise ValueError(
        f"an entry of `then` cannot be read: {json.dumps(entry, default=str)}. Give a "
        'command, "git merge x", or a tool you have and its arguments, '
        '{"tool": "write", "args": {"path": "a.txt", "content": "..."}}'
    )


def files_of(args: dict[str, Any], context: Any) -> list[str]:
    """The files, and the folder of a diff, that the asker wants to show."""
    options = [one for one in _entries(args.get("options")) if isinstance(one, dict)]
    shown = (one for given in (args, *options) for one in _entries(given.get("show")))
    return [path for one in shown if (path := path_of(one, context))]


def _entries(raw: Any) -> list[Any]:
    """The entries of a list; a call written as text gives it as JSON."""
    if isinstance(raw, str) and raw.lstrip().startswith("["):
        with contextlib.suppress(ValueError):
            raw = json.loads(raw)
    return raw if isinstance(raw, list) else [raw] if raw else []


def _line(raw: Any) -> str:
    return " ".join(str(raw or "").split())[:MAX_TITLE]


__all__ = ["files_of", "left_out", "question_event", "shown_as", "title_of"]
