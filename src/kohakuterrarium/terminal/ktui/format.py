"""Short display strings for ktui: tool arguments, results, durations and token counts."""

import json
import re
from collections.abc import Iterable
from contextlib import suppress
from datetime import datetime
from typing import Any

from rich.cells import cell_len, set_cell_size

import kohakuterrarium.studio.setup.texts as texts
from kohakuterrarium.builtins.command_words.trigger import trigger_name
from kohakuterrarium.builtins.command_words.turn_error import said_in_short
from kohakuterrarium.builtins.plugins.permgate.arguments import (
    describe_args,
    shown_args,
)
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.core.constants import NO_MODEL
from kohakuterrarium.core.compact.aim import IDLE
from kohakuterrarium.core.compact.shown import skipped_words
from kohakuterrarium.core.jobs.label import (
    canonical_tool_name,
    delivery_labels,
    delivery_summary,
)
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.inbound import CRASHED, RESTARTED
from kohakuterrarium.studio.gems.talk.kinds import reason
from kohakuterrarium.utils.wording.answered import answered_line
from kohakuterrarium.utils.wording.plain import plain_text
from kohakuterrarium.utils.wording.signs import signs_shown

_HEADING = re.compile(r"#{1,6}\s")
# The argument that best identifies a call, per tool; other tools show their first string.
_KEY_ARGS: dict[str, tuple[str, ...]] = {
    "ask": ("title", "close"),
    "bash": ("command",),
    "shell": ("command",),
    "read": ("path", "file_path"),
    "write": ("path", "file_path"),
    "edit": ("path", "file_path"),
    "multi_edit": ("path", "file_path"),
    "glob": ("pattern",),
    "grep": ("pattern",),
    "web_fetch": ("url",),
    "canvas": ("title", "path", "pearl"),
    "web_search": ("query",),
    "kt_look": ("search", "at"),
    "kt_send": ("to",),
    "kt_start": ("title", "task"),
    "kt_work": ("what", "note", "state"),
}


# Tools that take a list of steps: its argument, and in each step what it does.
_STEPS = {"computer_do": ("steps", "do"), "browser_act": ("actions", "kind")}
# Steps whose text goes into a field of the screen.
_TYPED = frozenset({"type", "dialog"})
_DOTS = "••••••"


# How much a line shows of what the user had asked for.
WHY_CHARS = 40

# How many characters of a message are read for each column of the line that quotes it.
SAID_READ = 20

_MARKS = re.compile(r"([\\`*_\[\]<>~])")


def literal(text: Any) -> str:
    """``text`` for a Markdown body that shows it as it is, such as a path."""
    return _MARKS.sub(r"\\\1", str(text or ""))


# the noun of a tool-call group's header: "5 tool calls"
BATCH_TITLE = "tool calls"


# "400: C:/a/config.yaml: ", as a refusal about a config file begins.
_FILE_IN_FRONT = re.compile(
    r"^(?:\d+: )?(?:(?!: ).)*[\\/]([^\\/:]+\.(?:ya?ml|json|toml)): "
)


def reason_line(text: str) -> str:
    """A reason for a notice of one line: a config file in front by its name alone."""
    return _FILE_IN_FRONT.sub(r"\1: ", one_line(text, 600))


def who_is_in(names: Iterable[str]) -> str:
    """The creatures of a session: the first three by name, and how many more."""
    known = list(names)
    more = f" +{len(known) - 3}" if len(known) > 3 else ""
    return ", ".join(known[:3]) + more


def one_line(text: Any, limit: int = 80) -> str:
    """First line of ``text``, cut to ``limit`` columns of a terminal."""
    line = str(text or "").strip().split("\n", 1)[0]
    if len(line) <= limit and cell_len(line) <= limit:
        return line
    return set_cell_size(line[:limit], limit - 1).rstrip() + "…"


def said_line(text: Any, limit: int = 80) -> str:
    """How a message written in Markdown begins: its words in ``limit`` columns, no marks."""
    begins = str(text or "").strip()[: SAID_READ * limit]
    return one_line(" ".join(plain_text(begins).split()), limit)


def args_preview(tool: str, args: Any, limit: int = 72) -> str:
    """The identifying argument of a tool call, or a compact ``k=v`` list."""
    if not isinstance(args, dict) or not args:
        return _arg_line(args, limit) if isinstance(args, str) else ""
    if tool in _STEPS:
        listed, does = _STEPS[tool]
        if text := _steps_text(args.get(listed), does):
            return _arg_line(text, limit)
    for key in _KEY_ARGS.get(tool, ()):
        if args.get(key):
            return _arg_line(args[key], limit)
    for key, value in args.items():
        if isinstance(value, str) and value and not key.startswith("_"):
            return _arg_line(value, limit)
    shown = [
        f"{key}={json.dumps(value, ensure_ascii=False, default=str)}"
        for key, value in args.items()
        if not key.startswith("_")
    ]
    return _arg_line(" ".join(shown), limit)


def args_listed(tool: str, args: Any, limit: int = 72) -> str:
    """Every argument of a call by name, whole; empty when the line of the call says it all.

    Dots stand for what was typed into the screen: it may be a login.
    """
    if isinstance(args, str):
        return args if one_line(args, limit) != args.strip() else ""
    given = {k: v for k, v in (args or {}).items() if not k.startswith("_")}
    if len(given) == 1:
        [value] = given.values()
        if isinstance(value, str) and args_preview(tool, given, limit) == value.strip():
            return ""
    if tool in _STEPS:
        listed, does = _STEPS[tool]
        given = {k: _untyped(v, does) if k == listed else v for k, v in given.items()}
    return describe_args(shown_args(given), say) if given else ""


def _untyped(steps: Any, does: str) -> Any:
    """``steps`` with dots for what was typed, or for all when they cannot be read."""
    if isinstance(steps, str):
        with suppress(ValueError):
            steps = json.loads(steps)
    if not isinstance(steps, list):
        return _DOTS if steps else steps
    shown = []
    for step in steps:
        if isinstance(step, dict):
            step = dict(step)
            if step.get(does) in _TYPED and step.get("text"):
                step["text"] = _DOTS
            if "steps" in step:
                step["steps"] = _untyped(step["steps"], does)
        shown.append(step)
    return shown


def _arg_line(text: Any, limit: int) -> str:
    """What a call gets in one line, with the signs in it that nobody sees."""
    return one_line(signs_shown(one_line(text, limit)), limit)


def _steps_text(steps: Any, does: str) -> str:
    """The steps in a few words, without the pauses between others; "" for no such list."""
    if isinstance(steps, str) and steps.lstrip().startswith("["):
        try:
            steps = json.loads(steps)
        except ValueError:
            return ""
    if not (isinstance(steps, list) and steps):
        return ""
    if not all(isinstance(step, dict) and step.get(does) for step in steps):
        return ""
    acts = [step for step in steps if step[does] != "wait" or step.get("until")]
    named = (f"{step[does]} {_step_target(step, step[does])}" for step in acts or steps)
    return ", ".join(text.rstrip() for text in named)


def _step_target(step: dict, does: str) -> str:
    """What a step names beside its kind; of what is typed nothing."""
    match does:
        case "run":
            return str(step.get("code") or "").strip().split("\n")[0]
        case "open" | "menu":
            return str(step.get("text") or "")
        case "click" if step.get("text"):
            return f"“{step['text']}”"
        case "key" | "press":
            return str(step.get("keys") or step.get("key") or "")
    return ""


def result_summary(output: Any, limit: int = 80) -> str:
    """What a folded tool cell says about its result: a line count or the one line."""
    text = str(output or "").rstrip()
    if not text:
        return say("no output")
    lines = text.count("\n") + 1
    return say("{lines} lines", lines=lines) if lines > 1 else one_line(text, limit)


def duration(seconds: float) -> str:
    seconds = max(0.0, float(seconds or 0))
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, secs = divmod(int(seconds), 60)
    if minutes < 60:
        return f"{minutes}m{secs:02d}s"
    return f"{minutes // 60}h{minutes % 60:02d}m"


def said_at(message: dict) -> datetime | None:
    """When a channel message was sent, in the time of this computer."""
    at, written = message.get("ts"), message.get("timestamp")
    if isinstance(at, (int, float)) and at:
        return datetime.fromtimestamp(at).astimezone()
    if isinstance(written, datetime):
        return written.astimezone()
    try:
        return datetime.fromisoformat(written).astimezone() if written else None
    except ValueError:
        return None


def clock(seconds: float) -> str:
    """``1:05``, ``1:02:05``: a time that ticks."""
    minutes, secs = divmod(int(max(0.0, seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def age(seconds: float) -> str:
    """``3m ago``, ``2d ago``: a time that is over."""
    for ago, size in (
        (say("{n}d ago"), 86400),
        (say("{n}h ago"), 3600),
        (say("{n}m ago"), 60),
    ):
        if seconds >= size:
            return say(ago, n=int(seconds // size))
    return say("just now")


def waited(seconds: float) -> str:
    """How long something waits: it ticks for a day, then the days count."""
    return clock(seconds) if seconds < 86400 else age(seconds)


def tokens(n: int) -> str:
    n = int(n or 0)
    if n >= 999_950:
        return f"{n / 1_000_000:.1f}M"
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def size_text(count: float) -> str:
    """A number of bytes, as in ``34 MB``."""
    for unit in ("B", "KB", "MB"):
        if count < 1024:
            return f"{count:.0f} {unit}"
        count /= 1024
    return f"{count:.1f} GB"


# what tells calls of one tool apart in the labels of KT
_JOB_ID = re.compile(r"\[[0-9a-f]{6}\]")

# columns of the quote in the row of a message that waits
QUOTE_WAITS = 30


def with_files(said: str, files: int, quote: dict | None = None) -> str:
    """The words of a queued message in one short line, after how the message it answers
    begins and how many files it carries."""
    carried = [one_line(answered_line(quote), QUOTE_WAITS)] if quote else []
    carried += [many(files, "{n} file", "{n} files")] if files else []
    return " · ".join([*carried, *filter(None, [one_line(said, 70)])])


def waiting_line(item: dict) -> tuple[str, str]:
    """The row (text, tone) of an event that waits for the creature's next round."""
    files = item.get("files") or ()
    said = item.get("text" if "text" in item else "preview", "")
    if item.get("kind") not in ("user", "job"):
        said = said_line(said, 70)
    mine = item.get("kind") == "user"
    said = with_files(said, len(files), item.get("quote") if mine else None)
    sender = str(item.get("from", "") or "")
    if line := restart_line(sender):
        return say("  queued · {restart_line}", restart_line=line), "faint"
    match item.get("kind"):
        case "user" if item.get("unsent"):
            line = texts.text("chat.unsent", texts.system_language(), said=said)
            return f"  {line}", "attention"
        case "user":
            return say("  queued · {said}", said=said), "faint"
        case "channel":
            source = f"#{item.get('channel', '')} · {sender}"
            if quote := item.get("quote"):
                source += f" ↳ {quote['sender']}"
            if item.get("later"):
                line = say("  reads later · {source}: {said}", source=source, said=said)
                return line, "faint"
        case "job":
            named = _JOB_ID.sub("", said)
            return say("  queued · result of {said}", said=named), "faint"
        case kind:
            source = trigger_name(sender) or say(str(kind or "event"))
    return say("  queued · {source}: {said}", source=source, said=said), "faint"


_RESTARTS = {RESTARTED: "chat.restarted", CRASHED: "chat.crashed"}


def restart_line(trigger: Any) -> str:
    """What the chat says when a creature goes on after a restart of the server or of the
    process of the creatures; "" for any other ``trigger``."""
    key = _RESTARTS.get(trigger)
    return texts.text(key, texts.system_language()) if key else ""


def whole_of(data: dict) -> str:
    """All that came with a trigger, a drive turn or a page's message; "" for a restart."""
    if restart_line(data.get("trigger_id")):
        return ""
    return content_display_text(data.get("content") or data.get("objective") or "")


def trigger_line(data: dict, name: str = "") -> str:
    """The line of a fired trigger."""
    if line := restart_line(data.get("trigger_id")):
        return f"↻ {line}"
    if whys := data.get("why"):
        said = " · ".join(reason(why, say) for why in whys)
        return f"⚡ {say('woke up: {why}', why=one_line(said, 100))}"
    said = said_line(content_display_text(data.get("content", "")), 100)
    kind = str(data.get("event_type") or "")
    name = trigger_name(str(data.get("trigger_id") or name), kind)
    return f"⚡ {name or say('trigger')}" + (f": {said}" if said else "")


def drive_line(data: dict) -> str:
    """That a drive gave the creature a turn, and what for."""
    objective = one_line(str(data.get("objective") or ""), 80)
    return " · ".join(filter(None, (say("⟳ drive turn"), objective)))


def cleared_line(data: dict) -> str:
    """That the context was cleared, and how much of it."""
    count = data.get("messages_cleared", 0)
    messages = many(count, "{n} message", "{n} messages")
    return say("context cleared · {messages}", messages=messages)


def stop_line(data: dict) -> str:
    """That a turn ended before its end, and that the user stopped it."""
    if name := data.get(WRITTEN_BY):
        return say("◯ Stopped by {name}", name=name)
    return say("◯ Stopped by you" if data.get("stopped_by") else "◯ interrupted")


def page_line(data: dict) -> str:
    """The line of what a page sent to the creature."""
    said = one_line(data.get("content", ""), 100)
    return f"▤ {data.get('page', '')}" + (f": {said}" if said else "")


def delivered_line(data: dict) -> str:
    """The line of background results handed to the creature."""
    names = [canonical_tool_name(label) for label in delivery_labels(data)]
    return many(
        max(1, len(names)),
        "↙ background result delivered · {summary}",
        "↙ background {n} results delivered · {summary}",
        summary=delivery_summary(names),
    )


def skipped_line(data: dict, detail: str = "") -> str | None:
    """Why a compaction came to nothing; None when an error of the turn has said so."""
    reason = data.get("reason") or detail
    if reason == "summary_failed" and not data.get("error"):
        return None
    return say(skipped_words(reason))


def compacted_how(data: dict) -> str:
    """Why a compaction began, where that is not plain, and who wrote its summary."""
    why = say("while you were away") if data.get("because") == IDLE else ""
    return " · ".join(filter(None, (why, written_by(data))))


def generation_time(one: dict[str, Any]) -> str:
    """When a generation of a creature was made, or that it is how the creature is now."""
    if one["now"]:
        return say("now")
    made = datetime.fromisoformat(one["at"]).astimezone()
    today = made.date() == datetime.now().date()
    return made.strftime("%H:%M" if today else "%m-%d %H:%M")


def generation_line(one: dict[str, Any]) -> str:
    """A generation as the page names it: its time and what the user had asked for."""
    why = one_line(one["why"], WHY_CHARS) or say("changed by hand")
    if one["by"] == "back":
        why = say("went back to: {why}", why=why)
    return f"{generation_time(one)} · {why}"


def first_words(markdown: str) -> str:
    """The first line of a text that is no heading, to stand for the text."""
    lines = [line.strip() for line in markdown.splitlines() if line.strip()]
    return next((line for line in lines if not _HEADING.match(line)), markdown)


def written_by(data: dict) -> str:
    """Which model wrote the summary of a compaction and which one could not."""
    name = str(data.get("llm_name") or data.get("model") or "")
    if not isinstance(failed := data.get("failed_model"), dict):
        return say("by {name}", name=name) if name else ""
    said = say("{model} failed ({why})") + (", so {name} wrote it" if name else "")
    why = said_in_short(str(failed.get("error") or ""))
    return say(said, model=failed.get("model"), why=why, name=name)


def headed(title: str, text: str) -> str:
    """A heading and its text; a longer text stands below it."""
    return (
        f"{title}\n{text}"
        if "\n" in text
        else say("{name}: {value}", name=title, value=text)
    )


def model_shown(data: dict) -> str:
    """The model a ``session_info`` names, or that there is none yet."""
    name = str(data.get("llm_name") or data.get("model") or "")
    return say("no model") if name == NO_MODEL else name


def parse_detail(detail: str) -> tuple[str, str]:
    """Split KT's ``"[name] rest"`` activity detail; a ``[job]`` suffix on the name is dropped."""
    if detail.startswith("["):
        end = detail.find("]", 1)
        if end > 0:
            name = detail[1:end]
            if "[" in name:
                name = name[: name.index("[")]
            return name, detail[end + 2 :]
    return "", detail
