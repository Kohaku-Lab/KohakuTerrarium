"""Plain stdout output with streaming and resume-history support."""

import errno
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TextIO

from kohakuterrarium.builtins.prompt_line import prompt_line
from kohakuterrarium.core.conversation.file_note import FILE_NOTE
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.model import how_to_answer, in_full
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    select_live_event_ids,
)
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

trigger_name = deferred("kohakuterrarium.builtins.command_words.trigger:trigger_name")
file_note_line = deferred("kohakuterrarium.builtins.outputs.file_note:file_note_line")
many = deferred("kohakuterrarium.builtins.plain_words:many")
say = deferred("kohakuterrarium.builtins.plain_words:say")
_SAID = "kohakuterrarium.builtins.command_words.turn_error"
beside_started = deferred(f"{_SAID}:beside_started")
beside_title = deferred(f"{_SAID}:beside_title")
said_beside = deferred(f"{_SAID}:said_beside")

_FULL = frozenset({errno.ENOSPC, errno.EDQUOT})


@contextmanager
def _full_disk_is_no_error() -> Iterator[None]:
    """Go on when the output is a file on a full disk; the stream keeps the text."""
    try:
        yield
    except OSError as error:
        if error.errno not in _FULL:
            raise


def _write_safe(stream: TextIO, text: str) -> None:
    """Write text without letting console encoding or a full disk end the turn."""
    with _full_disk_is_no_error():
        try:
            stream.write(text)
            return
        except UnicodeEncodeError:
            pass

        encoding = getattr(stream, "encoding", None) or "utf-8"
        stream.write(text.encode(encoding, errors="replace").decode(encoding))


def _flush_safe(stream: TextIO) -> None:
    with _full_disk_is_no_error():
        stream.flush()


def _group_resume_events(events: list[dict]) -> list[dict]:
    """Group live-branch session events into condensed resume turns."""
    if not events:
        return []
    events = dedupe_adjacent_duplicate_events(events)
    live_ids = select_live_event_ids(events)
    turns: list[dict] = []
    current: dict = {"user": "", "text": "", "tools": []}
    said = SpokenText()

    for evt in map(as_shown, events):
        etype = evt.get("type", "")
        eid = evt.get("event_id")
        if isinstance(eid, int) and eid not in live_ids:
            continue
        if etype in ("user_input", "trigger_fired"):
            said = SpokenText()
        if etype == "user_input":
            if current["user"] or current["text"]:
                turns.append(current)
            # Multimodal content lists render as display text, not Python repr.
            current = {
                "user": content_display_text(evt.get("content", "")),
                "text": "",
                "tools": [],
            }
        elif etype == "trigger_fired":
            if current["user"] or current["text"]:
                turns.append(current)
            channel = evt.get("channel", "")
            sender = evt.get("sender", "")
            fired = trigger_name(
                str(evt.get("trigger_id") or ""), str(evt.get("event_type") or "")
            )
            current = {
                "user": f"[{f'#{channel} · {sender}' if channel else fired}]",
                "text": "",
                "tools": [],
            }
        elif etype in ("text", "text_chunk"):
            # Persisted full text and streamed chunks share one preview buffer.
            current["text"] += said.add(evt.get("content", ""))
            continue
        said.note(etype, evt)
        if etype == "tool_call":
            name = evt.get("name", "tool")
            if name not in current["tools"]:
                current["tools"].append(name)

    if current["user"] or current["text"]:
        turns.append(current)
    return turns


class StdoutOutput(BaseOutputModule):
    """Write complete and streamed assistant output to stdout.

    It shows a question of ``ask``, whose answer is the next line typed.
    """

    supports_interactive: bool = False
    # Whether it writes the questions of ``ask``, or somebody else shows them.
    writes_questions: bool = True

    def __init__(
        self,
        *,
        prefix: str = "",
        suffix: str = "\n",
        stream_suffix: str = "",
        flush_on_stream: bool = True,
    ):
        """Configure output framing and streaming flush behavior."""
        super().__init__()
        self.prefix = prefix
        self.suffix = suffix
        self.stream_suffix = stream_suffix
        self.flush_on_stream = flush_on_stream
        self._streaming = False
        self._has_output = False

    async def _on_start(self) -> None:
        """Log that stdout output is ready."""
        logger.debug("Stdout output started")

    async def _on_stop(self) -> None:
        """Log that stdout output has stopped."""
        logger.debug("Stdout output stopped")

    def _begin(self) -> None:
        with _full_disk_is_no_error():
            prompt_line.leave()

    async def on_processing_end(self) -> None:
        """Show the prompt again under what a turn wrote while it stood."""
        await self.flush()
        with _full_disk_is_no_error():
            prompt_line.again()

    async def write(self, content: str) -> None:
        """Write one complete output message."""
        if not content:
            return

        self._begin()
        output = ""
        if not self._has_output and self.prefix:
            output += self.prefix

        output += content + self.suffix

        _write_safe(sys.stdout, output)
        _flush_safe(sys.stdout)

        self._has_output = True
        self._streaming = False

    async def write_stream(self, chunk: str) -> None:
        """Write one streaming chunk without closing the message."""
        if not chunk:
            return

        self._begin()
        if not self._streaming and not self._has_output and self.prefix:
            _write_safe(sys.stdout, self.prefix)

        _write_safe(sys.stdout, chunk + self.stream_suffix)

        if self.flush_on_stream:
            _flush_safe(sys.stdout)

        self._streaming = True
        self._has_output = True

    async def emit(self, event: OutputEvent) -> None:
        """Write a question as text where somebody sits at the terminal."""
        asked = event.interactive and (event.payload or {}).get("question_id")
        if not (asked and is_terminal(sys.stdin)):
            await super().emit(event)
            return
        if not self.writes_questions:
            return
        await self.flush()
        self._begin()
        asks = in_full(event.payload, say)
        how = how_to_answer(event.payload, say)
        _write_safe(sys.stdout, f"\n? {asks}\n\n{how}\n")
        _flush_safe(sys.stdout)

    async def flush(self) -> None:
        """Flush stdout and add suffix if streaming."""
        if self._streaming:
            _write_safe(sys.stdout, self.suffix)
        _flush_safe(sys.stdout)
        self._streaming = False

    def reset(self) -> None:
        """Reset prefix and streaming state for the next turn."""
        self._has_output = False
        self._streaming = False

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        """Present side-conversation notices independently of assistant framing."""
        if activity_type == FILE_NOTE:
            self._begin()
            note = metadata.get("note")
            _write_safe(sys.stderr, f"\n{file_note_line(note) if note else detail}\n")
        if activity_type not in ("btw_started", "btw_result"):
            return
        title = beside_title(metadata)
        if activity_type == "btw_started":
            dot = "" if detail else " ·"
            shown = f"\n[{title}{dot} {beside_started(detail)}]\n"
        else:
            head = f"{title} · {say('error')}" if metadata.get("error") else title
            shown = f"\n[{head}]\n{said_beside(detail, metadata)}\n[/btw]\n"
        self._begin()
        _write_safe(sys.stdout, shown)
        _flush_safe(sys.stdout)
        prompt_line.again()

    async def on_resume(self, events: list[dict]) -> None:
        """Render a bounded summary of live session history after resume."""
        if not events:
            return

        turns = _group_resume_events(events)
        if not turns:
            return

        self._begin()
        said = many(len(turns), "{n} turn", "{n} turns")
        _write_safe(sys.stdout, f"\n--- {say('resumed session')} · {said} ---\n")
        for turn in turns:
            if turn["user"]:
                user_preview = turn["user"][:120]
                if len(turn["user"]) > 120:
                    user_preview += "..."
                _write_safe(sys.stdout, f"{say('you')}: {user_preview}\n")
            if turn["text"]:
                text_preview = turn["text"].strip()[:200]
                if len(turn["text"].strip()) > 200:
                    text_preview += "..."
                tools_str = ""
                if turn["tools"]:
                    names = ", ".join(turn["tools"])
                    tools_str = f"[{say('tools: {names}', names=names)}] "
                _write_safe(
                    sys.stdout, f"{say('creature')}: {tools_str}{text_preview}\n"
                )
        for event in events:
            if event.get("type") == FILE_NOTE:
                _write_safe(sys.stdout, f"{file_note_line(event)}\n")
        _write_safe(sys.stdout, f"--- {say('it goes on here')} ---\n\n")
        _flush_safe(sys.stdout)


class PrefixedStdoutOutput(StdoutOutput):
    """Stdout output with a configurable speaker prefix."""

    def __init__(
        self,
        prefix: str = "Assistant: ",
        **kwargs,
    ):
        super().__init__(prefix=prefix, **kwargs)

    async def write_with_prefix(self, content: str, prefix: str | None = None) -> None:
        """Write one message with an optional temporary prefix."""
        old_prefix = self.prefix
        if prefix is not None:
            self.prefix = prefix

        await self.write(content)

        self.prefix = old_prefix
