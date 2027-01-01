"""Notice-like cells of a ``CreatureView``: notices, Markdown notices, errors, cards, the
"older turns" mark, pictures, videos and sounds (kept as the conversation's artifacts),
compaction and progress rows. Mixed into ``CreatureView``, whose ``render`` dispatches here;
the state (``doc``, ``messages``, ``artifacts``, ``_compacting``, ``_progress``) belongs to the
view."""

from typing import Any

from kohakutui.ui import Card, Cell, Component, Markdown, Node, Progress, Status, Text
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.format import first_words, one_line
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    MediaPlace,
    given_cell,
    image_cell,
    media_cell,
)
from kohakuterrarium.terminal.ktui.view.state import Message
from kohakuterrarium.terminal.ktui.view.transcript import Transcript
from kohakuterrarium.terminal.ktui.words import say

# How long a line that waits for the end of a reply is shown as a passing notice.
TOLD_SECONDS = 12.0
FINDS_SHOWN = "ctrl+f finds only what is loaded here"


# What a creature is told or does, after which a question of before is not open any more.
SAID = {
    "user_message",
    "status_on",
    "text",
    "tool_start",
    "subagent_start",
    "tool_runs",
    "subagent_runs",
    "inbound",
}


def _marked(text: str) -> tuple[str | None, str]:
    """The mark that a line begins with, for the place of the bullet, and the rest."""
    mark, _, rest = text.partition(" ")
    if rest and len(mark) == 1 and not mark.isalnum() and cell_len(mark) == 1:
        return mark, rest
    return None, text


# So much of a text stands in the line that tells of it.
LINE_HOLDS = 80


class NoticeCells:
    app: Any
    doc: Transcript
    focused: bool
    messages: dict[int, Message]
    artifacts: list[tuple[str, str, str]]
    media: MediaPlace | None
    _assistant: Node | None
    _compacting: Node | None
    _progress: dict[str, Node]
    # the line about a question that waits for its answer
    _question: Node | None

    def _notice(
        self,
        text: str,
        tone: str = "muted",
        icon: str | None = None,
        whole: str = "",
    ) -> None:
        """One line; it opens to ``whole`` where that is more than a line holds."""
        self._assistant_end()
        if icon is None:
            icon, text = _marked(text)
        spec = Cell(role="system", icon=icon, children=[Text(text, tone=tone)])
        if whole.strip() != one_line(whole, LINE_HOLDS):
            spec = Cell(
                role="system",
                icon=icon,
                title=text,
                tone=tone,
                collapsed=True,
                children=[Text(whole.strip(), tone="muted")],
            )
        self._seal(spec)

    def _open_question(self, text: str) -> None:
        """A line that stands only until something is said."""
        self._assistant_end()
        said = Text(text, tone="attention")
        self._question = self.doc.add(Cell(role="system", children=[said]))

    def _question_passed(self, method: str, args: tuple, inline: bool) -> None:
        """Before ``method`` is drawn: takes the line away, or leaves it to scrollback."""
        if self._question is None:
            return
        command = method == "user_message" and args[0].startswith(("/", "!"))
        if method in SAID and not command:
            self.doc.discard(self._question)
        elif inline:
            self._question.seal()
        else:
            return
        self._question = None

    def tell(self, text: str) -> None:
        """A line that stays in the chat: after a running reply, and until then as a
        passing notice."""
        if self._assistant is not None:
            self.app.notify(text, "info", ttl=TOLD_SECONDS)
        self._seal_late(Cell(role="system", children=[Text(text, tone="muted")]))

    def _parts_notice(self, title: str, parts: list[Component]) -> None:
        """Whatever it is made of, under a title."""
        self._assistant_end()
        self._seal(Cell(role="system", title=title, tone="accent", children=parts))

    def _markdown_notice(
        self, title: str, body: str, collapsed: bool = False, late: bool = False
    ) -> None:
        """Markdown under a title; ``late`` waits for the end of a running reply."""
        spec = Cell(
            role="system",
            title=title,
            tone="accent",
            collapsed=collapsed or None,
            summary=one_line(first_words(body), self.room()) if collapsed else None,
            children=[Markdown(source=body)],
        )
        if late:
            self._seal_late(spec)
            return
        self._assistant_end()
        self._seal(spec)

    def _error(self, text: str) -> None:
        self._assistant_end()
        self._seal(Cell(role="error", children=[Text(text)]))

    def mark_older(self, turns: int, index: int | None = None) -> None:
        """The mark where a long history starts (``index``: its place in the document): its
        keys load turns before it. Without their number while not all of them are read.
        """
        spec = Cell(
            role="system",
            icon="↑",
            title=(
                say("older turns not shown")
                if self.goes_back
                else say("{turns} older turns not shown", turns=turns)
            ),
            detail=say("/older (or a click) loads more, /older all everything"),
            actions=[{"key": "l", "label": say("load older"), "value": "msg:older"}],
            children=[] if self._inline() else [Text(say(FINDS_SHOWN), tone="muted")],
        )
        node = self.doc.add_mark(spec, turns, index)
        node.seal()
        self.messages[node.id] = Message("older", "", None, node)

    def _older(self, turns: int) -> None:
        self.mark_older(turns)

    def _artifact(self, kind: str, url: str, name: str) -> None:
        if all(a[1] != url for a in self.artifacts):
            self.artifacts.append((kind, url, name))

    def _media(self, url: str, name: str, kind: str) -> None:
        self._artifact(kind, url, name)
        self._assistant_end()
        self._seal(media_cell(url, name, kind, self.media))

    def _given(self, url: str, name: str) -> None:
        cell = given_cell(url, name, self.media)
        if cell is not None:
            self._assistant_end()
            self._seal(cell)

    def _image(self, url: str, name: str = "") -> None:
        """A picture: drawn in half blocks from a data URL or a file, a link otherwise."""
        self._artifact("image", url, name)
        self._assistant_end()
        self._seal(image_cell(url, name, place=self.media))

    def _card(self, title: str, body: str) -> None:
        self._assistant_end()
        self._seal(Card(title=title or None, body=body))

    def _compact_start(self, round_num: int) -> None:
        if self._compacting is None:
            label = say(
                "compacting context · round {round_num} · you can keep chatting",
                round_num=round_num,
            )
            self._compacting = self.app.live.add(Status(label=label, tone="attention"))

    def _compact_end(
        self, round_num: int, summary: str, skipped: str | None, by: str = ""
    ) -> None:
        """``skipped`` is why it came to nothing, None when that was told before."""
        if self._compacting is not None:
            self._compacting.remove()
            self._compacting = None
        if skipped is None:
            return
        done = " · ".join(
            filter(
                None,
                (say("context compacted · round {round_num}", round_num=round_num), by),
            )
        )
        if summary and not skipped:
            self._markdown_notice(done, summary, collapsed=True, late=True)
            return
        said = Text(
            say("compaction skipped: {skipped}", skipped=skipped) if skipped else done,
            tone="muted" if skipped else "accent",
        )
        self._seal_late(Cell(role="system", icon=None, children=[said]))

    def _progress_update(
        self, key: str, label: str, value: Any, total: Any, done: bool
    ) -> None:
        node = self._progress.get(key)
        if done:
            if node is not None:
                node.remove()
                self._progress.pop(key, None)
            self._notice(f"✓ {label}", tone="ok")
            return
        if node is None:
            if not self.focused:
                return
            node = self.app.live.add(Progress(label=label, total=total))
            self._progress[key] = node
        if value is not None:
            node.update(label=label, total=total, value=value)
