import time

from textual.containers import Vertical
from textual.widgets import Collapsible, Static

from kohakuterrarium.builtins.tui._safe_text import escape_markup, plain
from kohakuterrarium.builtins.tui.widgets.helpers import _summarize_output
from kohakuterrarium.utils.counted import counted

_TITLE_ARGS_LIMIT = 50


def _compact_args_preview(preview: str) -> str:
    """Keep a title on one line and mark omitted argument text."""
    compact = " ".join(preview.split())
    if len(compact) <= _TITLE_ARGS_LIMIT:
        return compact
    return f"{compact[: _TITLE_ARGS_LIMIT - 1]}…"


class ToolBlock(Collapsible):
    """Display a tool call and its result in a collapsible block."""

    DEFAULT_CSS = """
    ToolBlock {
        height: auto;
        margin: 0;
        padding: 0;
    }
    ToolBlock > Contents {
        height: auto;
        max-height: 8;
        overflow-y: auto;
        padding: 0 1;
    }
    ToolBlock > CollapsibleTitle {
        background: transparent;
    }
    ToolBlock > CollapsibleTitle:hover {
        background: #5A4FCF 15%;
    }
    ToolBlock > CollapsibleTitle:focus {
        background: #5A4FCF 15%;
    }
    ToolBlock.-running > CollapsibleTitle {
        color: #D4920A;
    }
    ToolBlock.-done > CollapsibleTitle {
        color: #5A4FCF;
    }
    ToolBlock.-error > CollapsibleTitle {
        color: #E74C3C;
    }
    .tool-output {
        height: auto;
        color: $text-muted;
    }
    .tool-args {
        height: auto;
        width: 1fr;
        color: $text-muted;
        text-wrap: wrap;
    }
    """

    BUTTON_OPEN = "[-]"
    BUTTON_CLOSED = "[+]"

    def __init__(
        self,
        tool_name: str,
        args_preview: str = "",
        tool_id: str = "",
        args_detail: str = "",
        **kwargs,
    ):
        self.tool_name = tool_name
        self.tool_id = tool_id
        self.args_preview = args_preview
        self.args_detail = args_detail
        self.state = "running"
        self.result_summary = ""
        self.start_time = time.monotonic()
        self._args_widget = Static(
            plain(f"Arguments:\n{args_detail}") if args_detail else "",
            classes="tool-args",
        )
        self._output_widget = Static("", classes="tool-output")
        title = self._build_title()
        super().__init__(
            self._args_widget,
            self._output_widget,
            title=title,
            collapsed=True,
            **kwargs,
        )
        self.add_class("-running")

    def _build_title(self) -> str:
        if self.state == "running":
            elapsed = time.monotonic() - self.start_time
            parts = [f"\u25cb {self.tool_name}"]
            if self.args_preview:
                parts.append(f"  {_compact_args_preview(self.args_preview)}")
            if elapsed >= 0.5:
                parts.append(f"  ({elapsed:.1f}s)")
            return escape_markup("".join(parts))
        elif self.state == "done":
            parts = [f"\u25cf {self.tool_name}"]
            if self.args_preview:
                parts.append(f"  {_compact_args_preview(self.args_preview)}")
            if self.result_summary:
                parts.append(f"  ({self.result_summary})")
            return escape_markup("".join(parts))
        elif self.state == "error":
            parts = [f"\u2717 {self.tool_name}"]
            if self.result_summary:
                parts.append(f"  {self.result_summary[:60]}")
            return escape_markup("".join(parts))
        return escape_markup(f"? {self.tool_name}")

    def mark_done(self, output: str = "", summary: str = "") -> None:
        self.state = "done"
        self.result_summary = summary or _summarize_output(output)
        if output:
            self._output_widget.update(plain(output[:3000]))
        self.remove_class("-running")
        self.add_class("-done")
        self.title = self._build_title()

    def mark_error(self, error: str = "", output: str = "") -> None:
        self.state = "error"
        self.result_summary = error[:80]
        shown = "\n".join(dict.fromkeys(filter(None, (error, output))))
        if shown:
            self._output_widget.update(plain(shown[:3000]))
        self.remove_class("-running")
        self.add_class("-error")
        self.title = self._build_title()


class SubAgentBlock(Collapsible):
    """Display a sub-agent and its nested tool activity."""

    DEFAULT_CSS = """
    SubAgentBlock {
        height: auto;
        margin: 0;
        padding: 0;
        background: $boost;
    }
    SubAgentBlock > Contents {
        height: auto;
        max-height: 10;
        overflow-y: auto;
        padding: 0 0 0 2;
    }
    SubAgentBlock > CollapsibleTitle {
        background: transparent;
    }
    SubAgentBlock > CollapsibleTitle:hover {
        background: #A57EAE 15%;
    }
    SubAgentBlock > CollapsibleTitle:focus {
        background: #A57EAE 15%;
    }
    SubAgentBlock.-running > CollapsibleTitle {
        color: #A57EAE;
    }
    SubAgentBlock.-done > CollapsibleTitle {
        color: #A57EAE;
    }
    SubAgentBlock.-error > CollapsibleTitle {
        color: #E74C3C;
    }
    SubAgentBlock.-interrupted > CollapsibleTitle {
        color: #D4920A;
    }
    .sa-tools {
        height: auto;
    }
    .sa-tool-line {
        height: 1;
        margin: 0 0 0 2;
        color: #0F52BA;
    }
    .sa-tool-line.-done {
        color: #5A4FCF;
    }
    .sa-tool-line.-error {
        color: #E74C3C;
    }
    .sa-result {
        height: auto;
        max-height: 6;
        overflow-y: auto;
        color: $text-muted;
        padding: 0 1;
    }
    """

    BUTTON_OPEN = "[-]"
    BUTTON_CLOSED = "[+]"

    def __init__(
        self,
        agent_name: str,
        sa_task: str = "",
        agent_id: str = "",
        **kwargs,
    ):
        self.agent_name = agent_name
        self.sa_task = sa_task
        self.agent_id = agent_id
        self.state = "running"
        self.result_summary = ""
        self.start_time = time.monotonic()
        self._tools_container = Vertical(classes="sa-tools")
        self._result_widget = Static("", classes="sa-result")
        # Unique keys preserve repeated same-name calls; the name index lets legacy
        # completion events find the first still-running call.
        self._tool_lines: dict[str, Static] = {}
        self._tool_counter: int = 0
        self._tool_name_keys: dict[str, list[str]] = {}
        super().__init__(
            self._tools_container,
            self._result_widget,
            title=self._build_title(),
            collapsed=False,
            **kwargs,
        )
        self.add_class("-running")

    def _build_title(self) -> str:
        if self.state == "running":
            elapsed = time.monotonic() - self.start_time
            parts = [f"\u25cb {self.agent_name}"]
            if self.sa_task:
                parts.append(f"  {self.sa_task[:40]}")
            if elapsed >= 0.5:
                parts.append(f"  ({elapsed:.1f}s)")
            return escape_markup("".join(parts))
        elif self.state == "done":
            parts = [f"\u25cf {self.agent_name}"]
            if self.result_summary:
                parts.append(f"  ({self.result_summary})")
            return escape_markup("".join(parts))
        elif self.state == "interrupted":
            return escape_markup(f"\u25cb {self.agent_name}  (interrupted)")
        else:
            parts = [f"\u2717 {self.agent_name}"]
            if self.result_summary:
                parts.append(f"  {self.result_summary[:50]}")
            return escape_markup("".join(parts))

    def add_tool_line(self, tool_name: str, args_preview: str = "") -> str:
        """Add a tool entry and return its update key."""
        key = f"{tool_name}_{self._tool_counter}"
        self._tool_counter += 1
        text = f"\u25cb {tool_name}"
        if args_preview:
            text += f"  {_compact_args_preview(args_preview)}"
        line = Static(plain(text), classes="sa-tool-line")
        line._raw_text = text
        self._tool_lines[key] = line
        self._tool_name_keys.setdefault(tool_name, []).append(key)
        try:
            self._tools_container.mount(line)
        except Exception as e:
            _ = e
            # Tool activity may arrive before the nested container is mounted.
            if not hasattr(self, "_pending_tool_lines"):
                self._pending_tool_lines = []
            self._pending_tool_lines.append(line)
        return key

    def on_mount(self) -> None:
        """Mount deferred tool lines and apply their state classes."""
        if hasattr(self, "_pending_tool_lines"):
            for line in self._pending_tool_lines:
                self._tools_container.mount(line)
                if hasattr(line, "_deferred_class"):
                    line.add_class(line._deferred_class)
            del self._pending_tool_lines

    def update_tool_line(
        self, tool_name: str, done: bool = True, error: bool = False
    ) -> None:
        """Complete the first running tool entry with the given name."""
        keys = self._tool_name_keys.get(tool_name, [])
        line = None
        for key in keys:
            candidate = self._tool_lines.get(key)
            if candidate and getattr(candidate, "_raw_text", "").startswith("\u25cb "):
                line = candidate
                break
        if not line:
            return
        old_text = getattr(line, "_raw_text", "")
        new_text = old_text.replace("\u25cb ", "\u25cf " if done else "\u2717 ", 1)
        line._raw_text = new_text
        line.update(plain(new_text))
        cls = "-error" if error else "-done"
        # Preserve state for lines whose widgets have not mounted yet.
        line._deferred_class = cls
        line.add_class(cls)

    def mark_done(
        self,
        output: str = "",
        tools_used: list[str] | None = None,
        turns: int = 0,
        duration: float = 0,
    ) -> None:
        self.state = "done"
        parts = []
        if tools_used:
            parts.append(", ".join(tools_used))
        if turns:
            parts.append(counted(turns, "turn"))
        if duration >= 0.1:
            parts.append(f"{duration:.1f}s")
        self.result_summary = "; ".join(parts) if parts else ""
        if output:
            self._result_widget.update(plain(output[:2000]))
        self.remove_class("-running")
        self.add_class("-done")
        self.title = self._build_title()

    def mark_error(self, error: str = "") -> None:
        self.state = "error"
        self.result_summary = error[:60]
        if error:
            self._result_widget.update(plain(error[:2000]))
        self.remove_class("-running")
        self.add_class("-error")
        self.title = self._build_title()

    def mark_interrupted(self) -> None:
        self.state = "interrupted"
        self.remove_class("-running")
        self.add_class("-interrupted")
        self.title = self._build_title()


class CompactSummaryBlock(Collapsible):
    """Display context compaction progress and its summary."""

    DEFAULT_CSS = """
    CompactSummaryBlock {
        height: auto;
        margin: 1 0;
        padding: 0;
    }
    CompactSummaryBlock > Contents {
        height: auto;
        max-height: 12;
        overflow-y: auto;
        padding: 0 1;
    }
    CompactSummaryBlock > CollapsibleTitle {
        background: transparent;
    }
    CompactSummaryBlock > CollapsibleTitle:hover {
        background: #0F52BA 15%;
    }
    CompactSummaryBlock > CollapsibleTitle:focus {
        background: #0F52BA 15%;
    }
    CompactSummaryBlock.-running > CollapsibleTitle {
        color: #D4920A;
    }
    CompactSummaryBlock.-done > CollapsibleTitle {
        color: #0F52BA;
    }
    .compact-body {
        height: auto;
        color: $text-muted;
    }
    """

    BUTTON_OPEN = "[-]"
    BUTTON_CLOSED = "[+]"

    def __init__(self, summary: str, done: bool = False, **kwargs):
        self._body = Static(plain(summary), classes="compact-body")
        if done:
            title = "\u25cf Context auto-compact"
        else:
            title = "\u25cb Context auto-compact"
        super().__init__(self._body, title=title, collapsed=True, **kwargs)
        self.add_class("-done" if done else "-running")

    def mark_done(self, summary: str) -> None:
        """Complete the compaction block with its summary."""
        self._body.update(plain(summary))
        self.title = "\u25cf Context auto-compact"
        self.remove_class("-running")
        self.add_class("-done")
