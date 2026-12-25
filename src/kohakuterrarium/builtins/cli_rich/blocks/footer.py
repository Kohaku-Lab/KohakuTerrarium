"""Footer block — single-line status displayed at the bottom of the live region.

Shows token usage (cumulative), model, mode hints, compaction state,
and (when the composer is multiline) the cursor's line/column position.

Token accounting matches the TUI + web frontends:
  ↑ = accumulated INPUT tokens across every LLM call in this session
  ↓ = accumulated OUTPUT tokens
  ctx% = last-call prompt tokens / max_context (not cumulative — ctx%
          represents how full the current context window is, NOT the
          total over the session)

Colors shift as the context window fills:
  < 60%  dim (default)
  60-79% yellow
  80-89% bright_yellow (stronger warning)
  >= 90% bold red (about-to-compact warning)
"""

from rich.text import Text

from kohakuterrarium.builtins.cli_rich.theme import COLOR_FOOTER
from kohakuterrarium.builtins.ktui.words import say

_WHILE_WORKING = (
    ("esc", "interrupt"),
    ("ctrl+b", "to background"),
    ("ctrl+x", "cancel the newest in the background"),
)
_WHILE_IDLE = (
    ("/help", "commands"),
    ("shift+enter", "new line"),
    ("ctrl+d", "quit"),
)


def _keys(pairs: tuple[tuple[str, str], ...]) -> str:
    return "  ".join(f"{key}={say(what)}" for key, what in pairs)


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _context_style(pct: int) -> str:
    """Pick a style for the ``ctx N%`` span based on fill ratio."""
    if pct >= 90:
        return "bold red"
    if pct >= 80:
        return "bright_yellow"
    if pct >= 60:
        return "yellow"
    return COLOR_FOOTER


class FooterBlock:
    """One-line status footer at the bottom of the live region."""

    def __init__(self):
        self._input_tokens = 0
        self._output_tokens = 0
        self._cached_tokens = 0
        self._last_prompt_tokens = 0
        self._max_context = 0
        self._model = ""
        self._compacting = False
        self._processing = False
        self._cursor_line: int = 0
        self._cursor_col: int = 0
        self._cursor_total_lines: int = 0

    def update_tokens(
        self,
        prompt: int = 0,
        completion: int = 0,
        max_ctx: int = 0,
        cached: int = 0,
        context: int = 0,
    ) -> None:
        """Accumulate call usage and retain ``context``, else its prompt, as context fill."""
        self._input_tokens += max(0, prompt)
        self._output_tokens += max(0, completion)
        self._cached_tokens += max(0, cached)
        if context or prompt > 0:
            self._last_prompt_tokens = context or prompt
        if max_ctx:
            self._max_context = max_ctx

    def restore_tokens(
        self,
        input_total: int = 0,
        output_total: int = 0,
        cached_total: int = 0,
        last_prompt: int = 0,
    ) -> None:
        """Set cumulative totals from session history (on resume)."""
        self._input_tokens = input_total
        self._output_tokens = output_total
        self._cached_tokens = cached_total
        self._last_prompt_tokens = last_prompt

    def update_model(self, model: str) -> None:
        self._model = model

    def set_compacting(self, value: bool) -> None:
        self._compacting = value

    def set_processing(self, value: bool) -> None:
        self._processing = value

    def update_cursor(self, line: int, col: int, total_lines: int) -> None:
        """Update the one-indexed composer position shown for multiline input."""
        self._cursor_line = line
        self._cursor_col = col
        self._cursor_total_lines = total_lines

    def __rich__(self) -> Text:
        # Separate spans let context fill carry an independent warning color.
        line = Text(style=COLOR_FOOTER)
        sep = "  ·  "
        first = True

        def _push_sep() -> None:
            nonlocal first
            if not first:
                line.append(sep)
            first = False

        if self._max_context > 0 and self._last_prompt_tokens > 0:
            pct = int(self._last_prompt_tokens / self._max_context * 100)
            _push_sep()
            line.append(
                f"ctx {pct}%/{_fmt_tokens(self._max_context)}",
                style=_context_style(pct),
            )

        if self._input_tokens or self._output_tokens:
            tok = Text()
            tok.append(f"{_fmt_tokens(self._input_tokens)}↑")
            if self._cached_tokens > 0:
                cached = _fmt_tokens(self._cached_tokens)
                tok.append(f" ({say('cache {n}', n=cached)})")
            tok.append(f" {_fmt_tokens(self._output_tokens)}↓")
            _push_sep()
            line.append(tok)

        if self._model:
            _push_sep()
            line.append(self._model)

        if self._compacting:
            _push_sep()
            line.append(f"⟳ {say('summarizes older messages')}", style="bold yellow")

        if self._cursor_total_lines >= 2:
            _push_sep()
            line.append(
                say(
                    "line {line}/{lines} column {column}",
                    line=self._cursor_line,
                    lines=self._cursor_total_lines,
                    column=self._cursor_col,
                ),
                style="dim",
            )

        # Keep mode hints last so narrow terminals discard them first.
        _push_sep()
        if self._processing:
            line.append(_keys(_WHILE_WORKING))
        else:
            line.append(_keys(_WHILE_IDLE))

        if first:
            return Text(say("ready"), style=COLOR_FOOTER)
        return line
