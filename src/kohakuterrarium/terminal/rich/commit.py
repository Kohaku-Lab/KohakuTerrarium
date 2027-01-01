"""Scrollback commit helpers + session-event replay for the rich CLI.

These run inside ``app.run_in_terminal`` while the prompt_toolkit
Application is alive (so the cursor moves above the app area first),
or directly to stdout when the app hasn't started yet (e.g. during
the resume replay before ``app.run_async``).
"""

import sys
from typing import TYPE_CHECKING, Any

from prompt_toolkit.application import run_in_terminal
from rich.console import Console
from rich.markup import escape
from rich.rule import Rule
from rich.text import Text

from kohakuterrarium.terminal.rich.blocks.message import AssistantMessageBlock
from kohakuterrarium.terminal.rich.blocks.tool import ToolCallBlock
from kohakuterrarium.terminal.rich.live_region import render_to_ansi
from kohakuterrarium.terminal.rich.runtime import spawn
from kohakuterrarium.builtins.command_words.turn_error import (
    said_error,
    said_service_error,
    said_subagent_error,
)
from kohakuterrarium.terminal.rich.theme import COLOR_USER, ICON_USER
from kohakuterrarium.builtins.outputs.file_note import file_note_line
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.builtins.outputs.stdout import _write_safe
from kohakuterrarium.core.jobs.ending import ending_of
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.session.command_answers import (
    COMMAND_ANSWERS,
    COMMAND_ERROR,
    in_order_given,
)
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    select_live_event_ids,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.steps.typed import line_without_typed, without_typed

if TYPE_CHECKING:
    from kohakuterrarium.terminal.rich.app.app import RichCLIApp

logger = get_logger(__name__)

# Clear scrollback, move home, then clear the visible screen.
_CLEAR = "\x1b[3J\x1b[H\x1b[2J"


class ScrollbackCommitter:
    """Commit Rich output to terminal scrollback without corrupting the live area."""

    def __init__(self, app: "RichCLIApp"):
        self.app = app
        # Logical blocks are separated by exactly one blank line.
        self._last_was_blank: bool = True
        # Defer closing rules so adjacent tool blocks can share one separator.
        self._pending_block_close: bool = False
        # Capture method calls per creature for focused-log redraws.
        self._capture_target: str | None = None
        self._captures: dict[str, list[tuple[str, tuple]]] = {}
        self._replaying: bool = False
        # What the next write brings to the terminal, all at once.
        self._unwritten: list[str] = []
        self._write_waits: bool = False

    def set_capture_target(self, creature_id: str | None) -> None:
        """Capture subsequent commits under a creature, or disable capture."""
        self._capture_target = creature_id
        if creature_id is not None:
            self._captures.setdefault(creature_id, [])

    def captured_for(self, creature_id: str) -> list[tuple[str, tuple]]:
        return list(self._captures.get(creature_id, []))

    def clear_capture(self, creature_id: str) -> None:
        self._captures.pop(creature_id, None)

    def set_replay_mode(self, replaying: bool) -> None:
        """While True, commits do NOT get appended to capture buckets."""
        self._replaying = replaying

    def remember(self, creature_id: str, method: str, *args: Any) -> None:
        """Keep a commit for the view of a creature without writing it."""
        self._captures.setdefault(creature_id, []).append((method, args))

    def _record(self, method: str, args: tuple) -> bool:
        """Keep a commit for its creature; true when that creature is in view."""
        if self._replaying or self._capture_target is None:
            return True
        self.remember(self._capture_target, method, *args)
        return self._in_view()

    def _in_view(self) -> bool:
        if self._replaying or not getattr(self.app, "multi_creature_enabled", False):
            return True
        return self._capture_target in (None, self.app.focus_controller.focus_id)

    def renderable(self, renderable: Any) -> None:
        if not self._record("renderable", (renderable,)):
            return
        self.flush_block_close()
        width = self.app._terminal_width()
        ansi = render_to_ansi(renderable, width)
        # Dense renderables need whitespace boundaries from neighboring blocks.
        self._ensure_leading_blank()
        self.ansi(ansi)
        self.blank_line()

    def block_renderable(self, renderable: Any) -> None:
        """Commit a tool block with double outer rules and shared inner seams."""
        if not self._record("block_renderable", (renderable,)):
            return
        width = self.app._terminal_width()
        content_ansi = render_to_ansi(renderable, width)
        # _raw_ansi owns trailing-newline normalization for rules and content.
        outer_rule_ansi = render_to_ansi(
            Rule(style="bright_black", characters="═"), width
        )
        seam_rule_ansi = render_to_ansi(Rule(style="bright_black"), width)

        if not self._pending_block_close:
            self._ensure_leading_blank()
            self._raw_ansi(outer_rule_ansi)
        else:
            self._raw_ansi(seam_rule_ansi)

        self._raw_ansi(content_ansi)
        # An extra newline here would create a blank row for single-line blocks.
        self._pending_block_close = True
        self._last_was_blank = False

    def flush_block_close(self) -> None:
        """Close an open tool-block sequence with its double outer rule."""
        if not self._pending_block_close or not self._in_view():
            return
        width = self.app._terminal_width()
        rule_ansi = render_to_ansi(Rule(style="bright_black", characters="═"), width)
        self._raw_ansi(rule_ansi)
        self._pending_block_close = False
        self._last_was_blank = False

    def text(self, markup: str) -> None:
        if not self._record("text", (markup,)):
            return
        self.flush_block_close()
        width = self.app._terminal_width()
        ansi = render_to_ansi(Text.from_markup(markup), width)
        self._ensure_leading_blank()
        self.ansi(ansi)
        self.blank_line()

    def user_message(self, text: str, written_by: str = "") -> None:
        """Print a message of the user, or of the other person ``written_by``."""
        text = f"{written_by}: {text}" if written_by else text
        if not self._record("user_message", (text,)):
            return
        self.flush_block_close()
        body = Text()
        body.append(f"{ICON_USER} ", style=COLOR_USER)
        body.append(text)
        width = self.app._terminal_width()
        ansi = render_to_ansi(body, width)
        self._ensure_leading_blank()
        self.ansi(ansi)
        self.blank_line()

    def assistant_message(self, text: str) -> None:
        # Reuse live rendering so replayed Markdown has identical layout.
        msg = AssistantMessageBlock()
        msg.append(text)
        self.renderable(msg.to_committed())

    def blank_line(self) -> None:
        """Emit a single blank line to scrollback — deduplicated.

        If the previous write already ended on a blank row, this call
        is a no-op. Keeps the "one blank between blocks" rule enforced
        even when multiple helpers each try to add their own bookend.
        """
        if not self._in_view():
            return
        self.flush_block_close()
        if self._last_was_blank:
            return
        self._raw_ansi("\n")
        self._last_was_blank = True

    def _ensure_leading_blank(self) -> None:
        """Emit a blank line if the previous commit didn't leave one."""
        if not self._last_was_blank:
            self._raw_ansi("\n")
            self._last_was_blank = True

    def new_page(self) -> None:
        """Clear the terminal; what was not written yet belongs to the page before."""
        self._unwritten.clear()
        self._pending_block_close = False
        self._raw_ansi(_CLEAR)
        self._last_was_blank = True

    def ansi(self, ansi: str) -> None:
        if not ansi:
            return
        self._raw_ansi(ansi)
        self._last_was_blank = ansi.endswith("\n\n")

    def _raw_ansi(self, ansi: str) -> None:
        """Write ANSI without mutating the public blank-line tracker."""
        if not ansi:
            return
        self._unwritten.append(ansi if ansi.endswith("\n") else f"{ansi}\n")
        if self.app.app is None:
            # Before Application startup, stdout already maps to real scrollback.
            self._write_out()
        elif not self._write_waits:
            self._write_waits = True
            spawn(self._write_above())

    def _write_out(self) -> None:
        """Bring everything unwritten to the terminal."""
        self._write_waits = False
        text = "".join(self._unwritten)
        self._unwritten.clear()
        try:
            _write_safe(sys.stdout, text)
            sys.stdout.flush()
        except Exception as e:
            logger.exception("scrollback write failed", error=str(e))

    async def _write_above(self) -> None:
        """Write above the live area, once the terminal is free."""
        if self.app.app is None:
            self._write_out()
            return
        try:
            await run_in_terminal(self._write_out, in_executor=False)
        except Exception as e:
            logger.exception("run_in_terminal failed", error=str(e))
        finally:
            # A write that failed must not keep the next one from starting.
            if self._unwritten:
                self._write_waits = False


class SessionReplay:
    """Replay recorded session events into terminal scrollback."""

    def __init__(self, app: "RichCLIApp"):
        self.app = app
        self._committer = app.committer
        # Buffer chunks so each replayed turn commits one assistant block.
        self._text_buffer: list[str] = []
        self._in_turn = False
        # Hold parent blocks until results arrive so child tools can attach.
        self._pending_sa_blocks: dict[str, ToolCallBlock] = {}
        # Tool output lives in tool_result events, so calls remain pending until then.
        self._pending_tool_blocks: dict[str, ToolCallBlock] = {}

    def replay(self, events: list[dict]) -> None:
        if not events:
            return
        scroll = Console(
            force_terminal=True,
            color_system="truecolor",
            legacy_windows=False,
            soft_wrap=False,
            emoji=False,
        )
        scroll.print(Text(f"--- {say('resumed session')} ---", style="dim"))
        scroll.print()

        events = dedupe_adjacent_duplicate_events(events)
        # Resume displays only the live branch after regeneration or edit-and-rerun.
        live_ids = select_live_event_ids(events)

        for event in in_order_given(events):
            eid = event.get("event_id")
            if isinstance(eid, int) and eid not in live_ids:
                continue
            self._handle_event(event)

        self._flush_text_buffer()
        # Interrupted calls without results remain visible with an empty body.
        for block in list(self._pending_tool_blocks.values()):
            block.set_done("")
            self._committer.block_renderable(block.to_committed())
        self._pending_tool_blocks.clear()
        self._committer.flush_block_close()

        scroll.print(Text(f"--- {say('it goes on here')} ---", style="dim"))
        scroll.print()

    def _handle_event(self, event: dict) -> None:
        etype = event.get("type", "")
        data = event.get("data", event)

        if etype == "user_input":
            # Web sessions persist multimodal content-part lists; Rich Text
            # only accepts str, so render display text first.
            content = content_display_text(data.get("content", ""))
            if content:
                self._committer.user_message(content, data.get(WRITTEN_BY, ""))
                self._committer.blank_line()
            return

        if etype == "processing_start":
            self._committer.blank_line()
            self._in_turn = True
            self._text_buffer.clear()
            return

        if etype in ("text", "text_chunk"):
            content = data.get("content", "")
            if content:
                self._text_buffer.append(content)
            return

        if etype == "processing_end":
            self._flush_text_buffer()
            self._committer.blank_line()
            self._in_turn = False
            return

        if etype == "tool_call":
            # Defer commit because output is stored in the matching tool_result.
            self._flush_text_buffer()
            call_id = data.get("call_id", "")
            block = ToolCallBlock(
                job_id=call_id,
                name=data.get("name", ""),
                args_preview=_format_args(data.get("name", ""), data.get("args", {})),
                kind="tool",
            )
            self._pending_tool_blocks[call_id] = block
            return

        if etype == "tool_result":
            call_id = data.get("call_id", "")
            block = self._pending_tool_blocks.pop(call_id, None)
            if block is None:
                # Preserve orphaned results even when the call event is absent.
                block = ToolCallBlock(
                    job_id=call_id,
                    name=data.get("name", ""),
                    args_preview="",
                    kind="tool",
                )
            ending = ending_of(call_id, data)
            if ending.ok:
                block.set_done(ending.text)
            else:
                said = said_service_error(ending.error, block.name)
                block.set_error(said, ending.text)
            # Match live tool separator behavior during replay.
            self._committer.block_renderable(block.to_committed())
            return

        if etype == "subagent_call":
            # Hold the parent until its result so intervening child events can attach.
            self._flush_text_buffer()
            job_id = data.get("job_id", "")
            task_text = str(data.get("task", ""))[:200]
            is_bg = bool(data.get("background", False))
            block = ToolCallBlock(
                job_id=job_id,
                name=data.get("name", ""),
                args_preview=task_text,
                kind="subagent",
            )
            if is_bg:
                block.promote_to_background()
                self._committer.renderable(block.build_dispatch_notice())
            self._pending_sa_blocks[job_id] = block
            return

        if etype == "subagent_tool":
            parent_id = data.get("job_id", "")
            parent = self._pending_sa_blocks.get(parent_id)
            if parent is None:
                return
            activity = data.get("activity", "")
            tool_name = data.get("tool_name", "")
            detail = data.get("detail", "")
            call = data.get("call", "")
            if activity == "tool_start":
                own = call or f"{tool_name}::{len(parent.children)}"
                child = ToolCallBlock(
                    job_id=f"{parent_id}::sub::{own}",
                    name=tool_name,
                    args_preview=line_without_typed(tool_name, detail),
                    kind="tool",
                    parent_job_id=parent_id,
                )
                parent.add_child(child)
            elif activity in ("tool_done", "tool_error"):
                for child in parent.children:
                    if call and child.job_id != f"{parent_id}::sub::{call}":
                        continue
                    if child.name == tool_name and child.status == "running":
                        if activity == "tool_error":
                            child.set_error(said_service_error(detail, tool_name))
                        else:
                            child.set_done(detail)
                        break
            return

        if etype == "subagent_result":
            self._flush_text_buffer()
            job_id = data.get("job_id", "")
            block = self._pending_sa_blocks.pop(job_id, None)
            if block is None:
                # Preserve orphaned sub-agent results without child history.
                block = ToolCallBlock(
                    job_id=job_id,
                    name=data.get("name", ""),
                    args_preview="",
                    kind="subagent",
                )
            ending = ending_of(job_id, data)
            if not ending.ok:
                block.set_error(said_subagent_error(ending.error), ending.text)
            else:
                block.set_done(
                    ending.text,
                    tools_used=data.get("tools_used", []),
                    turns=data.get("turns", 0),
                    total_tokens=data.get("total_tokens", 0),
                    prompt_tokens=data.get("prompt_tokens", 0),
                    completion_tokens=data.get("completion_tokens", 0),
                )
            self._committer.block_renderable(block.to_committed())
            return

        if etype == "file_note":
            self._flush_text_buffer()
            line = escape(file_note_line(data))
            self._committer.text(f"[dim]{line}[/dim]")
            return

        if etype in COMMAND_ANSWERS and data.get("detail"):
            self._flush_text_buffer()
            tone = "red" if etype == COMMAND_ERROR else "dim"
            said = escape(f"{data.get('command')}\n{data['detail']}")
            self._committer.text(f"[{tone}]{said}[/{tone}]")
            return

        if etype == "processing_error":
            self._flush_text_buffer()
            kind, error = data.get("error_type") or "Error", data.get("error", "")
            said = said_error(
                str(kind),
                str(error),
                returns_at=data.get("returns_at"),
                refusal=data.get("refusal"),
                stop_parts=data.get("stop_parts"),
            )
            label, text = map(escape, said)
            self._committer.text(f"[red]✗ {label}:[/red] {text}")
            return

    def _flush_text_buffer(self) -> None:
        if not self._text_buffer:
            return
        text = "".join(self._text_buffer).strip()
        self._text_buffer.clear()
        if not text:
            return
        self._committer.assistant_message(text)


def _format_args(name: str, args: dict) -> str:
    """Format a compact key-value argument preview."""
    args = without_typed(name, args)
    if not isinstance(args, dict) or not args:
        return ""
    parts = []
    for k, v in args.items():
        if k.startswith("_"):
            continue
        parts.append(f"{k}={str(v)[:40]}")
    return " ".join(parts)[:80]
