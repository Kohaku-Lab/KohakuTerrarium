"""Unified-diff renderer for tool outputs.

Used by edit / multi_edit / patch tool renderers in
``blocks.tool_renderers``. Parses a unified-diff text into per-file
hunks, then renders each line with:

  - left gutter of right-aligned line numbers (old for `-` / context,
    new for `+` / context)
  - sign column (``+`` / ``-`` / space)
  - syntax-highlighted content (language guessed from the filename
    extension — falls back to plain text)

Colors:
  - ``+`` lines: green content, green sign
  - ``-`` lines: red content, red sign
  - context:   dim foreground
  - hunk headers (``@@ … @@``): cyan

Truncation behaviour: if the total rendered line count exceeds
``max_lines``, the renderer cuts at a hunk boundary where possible and
appends ``… (N more lines)`` at the end.
"""

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from rich.console import Group, RenderableType
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from kohakuterrarium.builtins.ktui.words import many


@dataclass
class Hunk:
    """One @@ block of a unified diff."""

    old_start: int = 0
    old_count: int = 0
    new_start: int = 0
    new_count: int = 0
    heading: str = ""
    lines: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class FileDiff:
    """All hunks that touched a single file."""

    old_path: str = ""
    new_path: str = ""
    hunks: list[Hunk] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        # Prefer the new path while ignoring git prefixes and deletion sentinels.
        for candidate in (self.new_path, self.old_path):
            if not candidate or candidate == "/dev/null":
                continue
            name = candidate
            if name.startswith(("a/", "b/")):
                name = name[2:]
            return name
        return "(unknown)"


def more_lines(n: int) -> str:
    """How many lines are not shown."""
    return many(n, "… {n} more line", "… {n} more lines")


_LEFT_OUT_RE = re.compile(r"^\.\.\. (\d+) more lines (removed|added)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")


def parse_unified_diff(text: str) -> list[FileDiff]:
    """Parse a unified diff into per-file FileDiff objects.

    Tolerant of missing ``---`` / ``+++`` headers (produces a single
    FileDiff with empty paths). Unknown / malformed lines are skipped.
    """
    files: list[FileDiff] = []
    current_file: FileDiff | None = None
    current_hunk: Hunk | None = None

    def _ensure_file() -> FileDiff:
        nonlocal current_file
        if current_file is None:
            current_file = FileDiff()
            files.append(current_file)
        return current_file

    for raw in text.splitlines():
        if raw.startswith("--- "):
            current_file = FileDiff(old_path=raw[4:].strip())
            current_hunk = None
            files.append(current_file)
            continue
        if raw.startswith("+++ "):
            f = _ensure_file()
            f.new_path = raw[4:].strip()
            current_hunk = None
            continue
        if raw.startswith("@@"):
            match = _HUNK_HEADER_RE.match(raw)
            if not match:
                continue
            old_start, old_count, new_start, new_count, heading = match.groups()
            hunk = Hunk(
                old_start=int(old_start),
                old_count=int(old_count or 1),
                new_start=int(new_start),
                new_count=int(new_count or 1),
                heading=heading.strip(),
            )
            _ensure_file().hunks.append(hunk)
            current_hunk = hunk
            continue
        if raw.startswith(
            (
                "index ",
                "diff --git",
                "similarity ",
                "rename ",
                "new file",
                "deleted file",
                "Binary files",
            )
        ):
            continue
        if current_hunk is None:
            continue
        if _LEFT_OUT_RE.match(raw):
            current_hunk.lines.append(("…", raw))
        elif raw.startswith("+"):
            current_hunk.lines.append(("+", raw[1:]))
        elif raw.startswith("-"):
            current_hunk.lines.append(("-", raw[1:]))
        elif raw.startswith(" "):
            current_hunk.lines.append((" ", raw[1:]))
        elif raw == "":
            current_hunk.lines.append((" ", ""))

    return files


def _guess_lexer(filename: str) -> str:
    """Map a filename to a Pygments / Rich Syntax lexer name."""
    if not filename:
        return "text"
    suffix = PurePosixPath(filename).suffix.lower().lstrip(".")
    table = {
        "py": "python",
        "pyi": "python",
        "ts": "typescript",
        "tsx": "tsx",
        "js": "javascript",
        "jsx": "jsx",
        "md": "markdown",
        "rs": "rust",
        "go": "go",
        "java": "java",
        "c": "c",
        "h": "c",
        "cpp": "cpp",
        "hpp": "cpp",
        "cc": "cpp",
        "rb": "ruby",
        "sh": "bash",
        "zsh": "bash",
        "bash": "bash",
        "fish": "fish",
        "toml": "toml",
        "yaml": "yaml",
        "yml": "yaml",
        "json": "json",
        "html": "html",
        "css": "css",
        "scss": "scss",
        "sql": "sql",
        "xml": "xml",
        "vue": "html",
    }
    return table.get(suffix, "text")


def _sign_style(sign: str) -> str:
    if sign == "+":
        return "green"
    if sign == "-":
        return "red"
    return "bright_black"


def _highlight_line(content: str, lexer: str, sign: str) -> Text:
    """Syntax-highlight a diff line and tint it by addition or deletion."""
    body = content.rstrip("\n")
    if sign == " ":
        return Text(body, style="bright_black")
    try:
        syntax = Syntax(
            body,
            lexer,
            theme="ansi_dark",
            background_color="default",
            line_numbers=False,
            word_wrap=False,
            code_width=None,
        )
        # Rich appends a newline that would create an empty row inside the table.
        highlighted = syntax.highlight(body)
        while highlighted.plain.endswith("\n"):
            highlighted = highlighted[:-1]
        out = Text()
        out.append(highlighted)
        out.stylize(_sign_style(sign))
        return out
    except Exception:
        return Text(body, style=_sign_style(sign))


def _render_hunk(hunk: Hunk, lexer: str, gutter_width: int) -> RenderableType:
    """Render a single hunk as a Rich Table.

    Columns:
      0. line number (old or new, depending on sign), right-aligned
      1. sign column (``+`` / ``-`` / space)
      2. content
    """
    table = Table.grid(padding=(0, 1))
    table.add_column(width=gutter_width, justify="right", style="bright_black")
    table.add_column(width=1)
    table.add_column(overflow="fold")

    header = Text()
    header.append(
        f"@@ -{hunk.old_start},{hunk.old_count} "
        f"+{hunk.new_start},{hunk.new_count} @@",
        style="cyan",
    )
    if hunk.heading:
        header.append(f"  {hunk.heading}", style="dim cyan")
    table.add_row("", Text(""), header)

    old_line = hunk.old_start
    new_line = hunk.new_start
    for sign, body in hunk.lines:
        if left_out := _LEFT_OUT_RE.match(body) if sign == "…" else None:
            old_line += int(left_out[1]) if left_out[2] == "removed" else 0
            new_line += int(left_out[1]) if left_out[2] == "added" else 0
            table.add_row("", Text(sign, style="dim"), Text(body[4:], style="dim"))
            continue
        if sign == "+":
            line_no = new_line
            new_line += 1
        elif sign == "-":
            line_no = old_line
            old_line += 1
        else:
            line_no = new_line
            old_line += 1
            new_line += 1
        sign_cell = Text(sign, style=_sign_style(sign))
        content_cell = _highlight_line(body, lexer, sign)
        table.add_row(str(line_no), sign_cell, content_cell)

    return table


def _gutter_width(files: list[FileDiff]) -> int:
    """Compute a shared gutter width for the largest line number."""
    largest = 1
    for f in files:
        for h in f.hunks:
            largest = max(largest, h.old_start + h.old_count, h.new_start + h.new_count)
    return max(2, len(str(largest)))


def render_unified_diff(
    text: str,
    max_lines: int = 40,
    default_filename: str = "",
) -> RenderableType:
    """Render a unified diff by file, truncating only at hunk boundaries."""
    files = parse_unified_diff(text)
    if not files:
        # Malformed diff output must remain visible as plain text.
        return Text(text.rstrip("\n"))

    gutter = _gutter_width(files)
    rendered: list[RenderableType] = []
    lines_used = 0
    total_body_lines = sum(len(h.lines) + 1 for f in files for h in f.hunks)

    for file_diff in files:
        if lines_used >= max_lines:
            break
        name = file_diff.display_name or default_filename or "(inline)"
        lexer = _guess_lexer(name)
        rendered.append(Text(f"📝 {name}", style="bold magenta"))
        lines_used += 1
        for hunk in file_diff.hunks:
            hunk_lines = len(hunk.lines) + 1
            if lines_used + hunk_lines > max_lines:
                break
            rendered.append(_render_hunk(hunk, lexer, gutter))
            lines_used += hunk_lines

    if lines_used < total_body_lines:
        remaining = total_body_lines - lines_used
        rendered.append(Text("  " + more_lines(remaining), style="dim"))

    return Group(*rendered)
