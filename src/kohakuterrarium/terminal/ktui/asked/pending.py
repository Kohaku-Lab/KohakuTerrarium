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

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.terminal.ktui.asked import card as asked
from kohakuterrarium.terminal.ktui.asked.card import (
    LATER,
    REPORTS_DRAFT,
    SHOW_ALL,
    Former,
    brief,
    is_asked,
    said,
)
from kohakuterrarium.terminal.ktui.format import headed, one_line
from kohakuterrarium.terminal.ktui.questions import (
    is_approval,
    said_args,
    said_options,
    said_prompt,
)
from kohakuterrarium.terminal.ktui.view.calls.change import Line, change_lines
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.view.view import CreatureView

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
# between sentences in one row
JOINED = " · "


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
    remarks: list[dict[str, Any]] = field(default_factory=list)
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
        text = said_prompt(payload) or payload.get("title") or ""
        return str(text).strip() or self.event.type

    @property
    def _is_approval(self) -> bool:
        return is_approval(self.event.payload or {})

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
    def _call_args(self) -> list[dict] | None:
        """The arguments of the call it asks about; None when it asks about no call."""
        args = (self.event.payload or {}).get("args") or []
        readable = all(
            isinstance(a, dict) and {"name", "value"} <= set(a) for a in args
        )
        return args if self._is_approval and readable else None

    @property
    def about(self) -> str:
        """What the question is about: the whole command, file or card."""
        payload = self.event.payload or {}
        if self.spec is not None:
            return brief(self.spec, self.remarks)
        if args := self._call_args:
            return said_args(args)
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
        if (args := self._call_args) is None:
            return None
        return change_lines(self.event.payload["tool"], args, context)

    def lines(self, context: int | None = None, listed: bool = False) -> list[Line]:
        """:attr:`body` line by line; of a change with ``context`` lines around it. ``listed``:
        the choices of a selection stand in its dialog and are left out."""
        change = self.change(context)
        if change is not None:
            rest = self._untitled
            return [(text, None) for text in rest.split("\n") if rest] + change
        body = self._untitled.strip() if listed and self._names_choices else self.body
        return [(text, None) for text in body.split("\n") if body]

    @property
    def gist(self) -> tuple[str, bool]:
        """What it is about in one row, such as the command or the file, and whether that is
        all there is."""
        lines = [line.strip() for line, _ in self.lines(listed=True) if line.strip()]
        if self.runs_on:
            return JOINED.join(lines), True
        return "".join(lines[self.rest : self.rest + 1]), len(lines) <= 1

    @property
    def rest(self) -> int:
        """How many of its :meth:`lines` say the rest of the question."""
        return sum(1 for line in self._untitled.split("\n") if line.strip())

    @property
    def runs_on(self) -> bool:
        """Whether its lines are sentences, which may follow one another in a row; those of a
        command or a file may not."""
        return self.spec is not None or self.event.type != "confirm"

    @property
    def explains_choices(self) -> bool:
        """Whether something is said of its choices, so that a list of few rows has room for
        some of them only."""
        return any(option.get("description") for option in self.options())

    @property
    def _names_choices(self) -> bool:
        """Whether its notice says the choices, for want of anything else."""
        about = (self.event.payload or {}).get("about")
        return self.event.type == "selection" and self.spec is None and not about

    @property
    def body(self) -> str:
        """What its notice says: :attr:`about` or the choices, after the rest of the question
        when the title cuts it."""
        parts = [self._untitled]
        if about := (self.event.payload or {}).get("about"):
            parts.append(str(about))
        elif self._names_choices:
            labels = [str(o.get("label", o.get("id", ""))) for o in self.options()]
            parts.append(" · ".join(labels))
        else:
            parts.append(self.about)
        return "\n".join(p.strip("\n") for p in parts if p.strip())

    def options(self) -> list[dict]:
        payload = self.event.payload or {}
        match self.event.type:
            case "confirm" if self._is_approval:
                return said_options(payload)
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

    def hold_call(self, asks: bool) -> None:
        """Whether the call it is about, or the one that asks it, waits for the answer."""
        job = self.view.job(str((self.event.payload or {}).get("job_id") or ""))
        if job is not None and job.ended is None:
            job.now(asks=asks)
            self.view.tell_wait(job)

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

    def dialog(self, clipped: bool, short: bool = False) -> Card | Picker | Prompt:
        """The dialog that answers it; ``clipped``: its notice does not show all of it.
        ``short``: in a terminal with few rows."""
        payload = self.event.payload or {}
        titled = self.head()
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
                    multiline=payload.get("multiline", True) or None,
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
            items=_answers(self.options(), clipped, short),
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


def _answers(options: list[dict], clipped: bool, short: bool) -> list[dict]:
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
        shown = "Show all of it"
        detail = say(shown if short else f"{shown} in the conversation")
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
