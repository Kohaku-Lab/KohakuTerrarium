"""One waiting approval or question: what its notice says and the dialog that answers it.

An approval's dialog is a list whose first, highlighted row declines. Its rows are named in
the detail column, which the list's filter does not search, so typed text never moves the
highlight onto another row.
"""

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, ClassVar

from kohakutui.ui import Card, Picker, Prompt
from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.asked import card as asked
from kohakuterrarium.builtins.ktui.asked.card import (
    LATER,
    REPORTS_DRAFT,
    SHOW_ALL,
    Former,
    brief,
    is_asked,
    said,
)
from kohakuterrarium.builtins.ktui.change import Line, change_lines
from kohakuterrarium.builtins.ktui.format import headed, one_line
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.modules.output.event import OutputEvent

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.view import CreatureView

# option ids that decline, the plainest first
DECLINING = (
    "deny",
    "reject",
    "decline",
    "no",
    "cancel",
    "abort",
    "dismiss",
    "skip",
)
TITLE_LIMIT = 70
ALLOW = "Allow tool: {tool}?"
ALLOW_SUB = "Allow tool: {tool}? (sub-agent {name})"
# what the answers of a tool approval say, by the id of the option
ANSWERS = {
    "allow_once": "Allow once",
    "allow_session": "Always allow {tool} in this session",
    "deny": "Deny",
    "never_ask": "Allow everything, never ask again",
}
# what an answer for the session holds for when it is more than one tool
FAMILIES = {"browser_*": "all browser tools", "computer_*": "all computer tools"}


@dataclass
class Pending:
    """One unanswered interactive event."""

    event: OutputEvent
    router: Any
    view: "CreatureView"
    created: float = field(default_factory=time.monotonic)
    # the prop of its dialog that is its title, by the kind of dialog
    HEAD: ClassVar[dict[str, str]] = {
        "prompt": "question",
        "picker": "title",
        "card": "title",
    }
    # what stands in its dialog and was not given as the answer; None: nothing typed
    typed: str | None = None
    # whether its dialog takes words now and not one of the answers it offers
    in_words: bool = False
    # what the user said to lines of its files, ``{place, text}``; it goes with the answer
    remarks: list[dict[str, str]] = field(default_factory=list)
    # the version before this one, if this ktui saw it
    former: Former | None = None

    @property
    def spec(self) -> dict | None:
        """What it says when it was put with ``ask``."""
        payload = self.event.payload or {}
        return payload if is_asked(payload) else None

    @property
    def waits(self) -> bool:
        """Whether the creature stands still until it is answered."""
        return self.spec is None or bool(self.spec.get("wait"))

    @property
    def id(self) -> str:
        return str(self.event.id or "")

    @property
    def question(self) -> str:
        """The whole question, as many lines as it has."""
        payload = self.event.payload or {}
        if self.spec is not None:
            return str(payload.get("title") or "")
        if self._is_approval:
            by = payload.get("subagent") or ""
            return say(ALLOW_SUB if by else ALLOW, tool=payload["tool"], name=by)
        text = payload.get("prompt") or payload.get("title") or ""
        return str(text).strip() or self.event.type

    @property
    def _is_approval(self) -> bool:
        payload = self.event.payload or {}
        offered = payload.get("options") or []
        return bool(payload.get("tool")) and any(
            option.get("id") == "allow_once" for option in offered
        )

    @property
    def title(self) -> str:
        return one_line(self.question, TITLE_LIMIT)

    @property
    def _untitled(self) -> str:
        """What the title leaves out of the question."""
        shown = self.title.removesuffix("…")
        rest = self.question.strip().removeprefix(shown)
        return f"…{rest.strip()}" if rest and self.title.endswith("…") else rest

    @property
    def about(self) -> str:
        """What the question is about: the whole command, file or card."""
        payload = self.event.payload or {}
        if self.spec is not None:
            return brief(self.spec)
        said = str(payload.get("detail") or payload.get("body") or "").strip("\n")
        if self.event.type != "card":
            return said
        rows = [
            headed(str(row.get("label") or ""), str(row.get("value") or ""))
            for row in payload.get("fields") or []
        ]
        parts = (
            payload.get("subtitle"),
            said.replace("**", ""),
            *rows,
            payload.get("footer"),
        )
        return "\n".join(str(part) for part in parts if part)

    def change(self, context: int | None = None) -> list[Line] | None:
        """The change of a file it asks about, if it is that (see :func:`change_lines`)."""
        payload = self.event.payload or {}
        args = payload.get("args") or []
        readable = all(
            isinstance(a, dict) and {"name", "value"} <= set(a) for a in args
        )
        if not (self._is_approval and readable):
            return None
        return change_lines(payload["tool"], args, context)

    def lines(self, context: int | None = None) -> list[Line]:
        """:attr:`body` line by line; of a change with ``context`` lines around it."""
        change = self.change(context)
        if change is not None:
            rest = self._untitled
            return [(text, None) for text in rest.split("\n") if rest] + change
        return [(text, None) for text in self.body.split("\n") if self.body]

    @property
    def body(self) -> str:
        """What its notice says: :attr:`about` or the choices, after the rest of the question
        when the title cuts it."""
        parts = [self._untitled]
        if about := (self.event.payload or {}).get("about"):
            parts.append(str(about))
        elif self.event.type == "selection" and self.spec is None:
            labels = [str(o.get("label", o.get("id", ""))) for o in self.options()]
            parts.append(" · ".join(labels))
        else:
            parts.append(self.about)
        return "\n".join(p.strip("\n") for p in parts if p.strip())

    def options(self) -> list[dict]:
        payload = self.event.payload or {}
        match self.event.type:
            case "confirm" if self._is_approval:
                return [self._approval_option(o) for o in payload["options"]]
            case "confirm":
                return list(payload.get("options") or []) or [
                    {"id": "confirm", "label": say("Yes"), "style": "primary"},
                    {"id": "cancel", "label": say("No"), "style": "danger"},
                ]
            case "card":
                return [
                    a for a in payload.get("actions") or [] if a.get("style") != "link"
                ]
            case "selection":
                return list(payload.get("options") or [])
            case _:
                return []

    def answer(self, action_id: str, values: dict) -> str:
        """An answer to it in words, as its dialog shows them."""
        if self.spec is not None:
            return one_line(said(self.spec, action_id, values), TITLE_LIMIT)
        if "text" in values:
            return one_line(str(values["text"]), TITLE_LIMIT)
        chosen = values.get("selected", action_id)
        labels = {o.get("id"): str(o.get("label") or o["id"]) for o in self.options()}
        picked = chosen if isinstance(chosen, list) else [chosen]
        return ", ".join(labels.get(one, str(one)) for one in picked)

    def _approval_option(self, option: dict) -> dict:
        payload = self.event.payload or {}
        said = ANSWERS.get(option.get("id"))
        if option.get("id") == "allow_session" and payload.get("subagent"):
            said = say("Always allow {tool} in this run")
        tool = payload["tool"]
        if option.get("id") == "allow_session":
            tool = payload.get("always") or tool
            tool = say(FAMILIES[tool]) if tool in FAMILIES else tool
        return {**option, "label": say(said, tool=tool)} if said else option

    def hold_call(self, asks: bool) -> None:
        """Whether the call it is about, or the one that asks it, waits for the answer."""
        job = self.view.job(str((self.event.payload or {}).get("job_id") or ""))
        if job is not None and job.ended is None:
            job.now(asks=asks)
            self.view.render("tool_asks", job.job_id, asks)

    def deadline(self) -> str:
        """The time it waits until, such as ``14:02:31``; nothing without a limit."""
        if not self.event.timeout_s:
            return ""
        left = self.event.timeout_s - (time.monotonic() - self.created)
        return f"{datetime.now() + timedelta(seconds=left):%H:%M:%S}"

    def head(self, who: str = "", place: str = "") -> str:
        """The title of its dialog: what is asked, who asks and which one of how many it is."""
        titled = self.title + (f"  ({who})" if who else "")
        return f"{titled} · {place}" if place else titled

    def dialog(self, clipped: bool, head: str = "") -> Card | Picker | Prompt:
        """The dialog that answers it; ``clipped``: its notice does not show all of it,
        ``head`` is what :meth:`head` returned."""
        payload = self.event.payload or {}
        titled = head or self.head()
        if self.spec is not None and not self.in_words:
            return asked.dialog(self.spec, titled, clipped, len(self.remarks))
        if self.spec is not None:
            return asked.words_dialog(titled, self.spec, self.typed)
        match self.event.type:
            case "ask_text":
                value = payload.get("default") if self.typed is None else self.typed
                return Prompt(
                    dock="input",
                    question=titled,
                    placeholder=payload.get("placeholder") or None,
                    multiline=bool(payload.get("multiline")) or None,
                    value=value or None,
                    esc=say("later"),
                    **REPORTS_DRAFT,
                )
            case "selection":
                multi = bool(payload.get("multi"))
                return Picker(
                    dock="input",
                    items=_choices(self.options(), payload.get("default"), multi),
                    multi=multi or None,
                    title=titled,
                    esc=say("later"),
                )
        return Picker(
            dock="input",
            items=_answers(self.options(), clipped),
            title=titled,
            placeholder=" ",
            esc=say("later"),
        )


def _choices(options: list[dict], default: Any, multi: bool) -> list[dict]:
    ticked = {str(d) for d in default} if isinstance(default, list) else set()
    items = []
    for option in options:
        value = str(option.get("id", option.get("label", "")))
        items.append(
            {
                "label": str(option.get("label", option.get("id", ""))),
                "value": value,
                "detail": option.get("description"),
                "group": option.get("group"),
                "checked": (value in ticked) if multi else None,
                "current": (value == str(default)) if not multi else None,
            }
        )
    return items


def declining_first(options: list[dict]) -> list[dict]:
    """``options`` in the order a dialog shows them."""
    ids = [str(o.get("id", "")) for o in options]
    declining = next((i for i in DECLINING if i in ids), None)
    return sorted(options, key=lambda option: option.get("id") != declining)


def _answers(options: list[dict], clipped: bool) -> list[dict]:
    """The rows of an approval: the declining option first, or "Later" when it has none."""
    options = declining_first(options)
    ids = [str(o.get("id", "")) for o in options]
    declining = next((i for i in DECLINING if i in ids), None)
    rows = [
        {
            "label": "✗" if value == declining else "•",
            "value": value,
            "detail": str(option.get("label", value)),
        }
        for value, option in zip(ids, options)
    ]
    later = {"label": "…", "value": LATER, "detail": say("Later")}
    rows.insert(len(rows) if declining else 0, later)
    if clipped:
        detail = say("Show all of it in the conversation")
        rows.append({"label": "↑", "value": SHOW_ALL, "detail": detail})
    return rows


def clip_rows(text: str, width: int, rows: int) -> tuple[str, int]:
    """As much of ``text`` as fits ``rows`` rows of ``width`` cells, and the lines left out
    (a line cut short counts)."""
    kept: list[str] = []
    lines = text.split("\n") if text else []
    for i, line in enumerate(lines):
        need = max(1, -(-cell_len(line) // width))
        if need > rows:
            if rows > 0:
                kept.append(_cut(line, width * rows))
            return "\n".join(kept), len(lines) - i
        kept.append(line)
        rows -= need
    return "\n".join(kept), 0


def _cut(line: str, cells: int) -> str:
    out, used = [], 1
    for ch in line:
        used += cell_len(ch)
        if used > cells:
            break
        out.append(ch)
    return "".join(out) + "…"
