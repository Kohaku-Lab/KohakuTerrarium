"""The words of a text written in Markdown, for places that draw plain text.

The web page has the same in ``state/message/plainText.js``; the cases of both are in
``tests/fixtures/plain_text.json``.
"""

import re

_FENCE = re.compile(r"\s*(?:```|~~~)")
_FENCED_LINE = re.compile(r"```.*\s")
_HEAD = re.compile(r"\s*(?:>\s?)*\s*(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s+)?)?")
# The row of dashes under the head of a table, on its own line and inside one.
_TABLE_RULE = re.compile(r"\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*…?\s*")
_FLAT_RULE = re.compile(r"\|\s*:?-{2,}:?\s*(?:\||…?$)")
_FLAT_RULES = re.compile(r"\|(?:\s*:?-+:?\s*(?:\||(?=…?$)))+")
_BARS = re.compile(r"(?:\s*\|)+\s*")
_CELL_END = re.compile(r"(?<!\\)\|")
_CODE = re.compile(r"(`[^`]+`)")
_OPEN_FENCE = re.compile(r"```[A-Za-z0-9_+-]*(?=\s|$)")
_CUT = "…"
_CUT_MARK = re.compile(r"(^|\s)(?:\*\*|`)(?=\S)")
_MARKS = (
    (re.compile(r'!?\[([^\]]*)\]\([^()\s]*(?:\s+"[^"]*")?\)'), r"\1"),
    (re.compile(r"<(https?://[^\s>]+)>"), r"\1"),
    (re.compile(r"(\s)(?:#{2,6}|[-*] \[[ xX]\])\s+"), r"\1"),
    (re.compile(r"\*\*(?=\S)([^*]*[^*\s])\*\*"), r"\1"),
    (
        re.compile(r"(^|[^A-Za-z0-9_])__(?=\S)([^_]*\s[^_]*[^_\s])__(?![A-Za-z0-9_])"),
        r"\1\2",
    ),
    (re.compile(r"~~(?=\S)([^~]*[^~\s])~~"), r"\1"),
    (
        re.compile(r"(^|[^A-Za-z0-9_*])\*(?=[^\s*])([^*]*[^*\s])\*(?![A-Za-z0-9_*])"),
        r"\1\2",
    ),
    (
        re.compile(r"(^|[^A-Za-z0-9_])_(?=[^\s_])([^_]*[^_\s])_(?![A-Za-z0-9_])"),
        r"\1\2",
    ),
)


def _words(piece: str) -> str:
    for mark, kept in _MARKS:
        piece = mark.sub(kept, piece)
    return piece


def _cells(line: str) -> str:
    """The words of a table row, without the lines between its cells."""
    cells = (cell.strip() for cell in _CELL_END.split(line))
    return " ".join(filter(None, cells)).replace(r"\|", "|")


def _plain(line: str) -> str:
    """What one line says; code keeps every character."""
    flat = _FLAT_RULE.search(_CODE.sub("", line)) is not None
    pieces = _CODE.split(_OPEN_FENCE.sub("", _HEAD.sub("", line, count=1)))
    for at, piece in enumerate(pieces):
        if at % 2:
            pieces[at] = piece[1:-1]
            continue
        if flat:
            piece = _BARS.sub(" ", _FLAT_RULES.sub("|", piece))
        pieces[at] = _words(piece)
    text = "".join(pieces)
    # A text that was cut short can have lost the closing mark.
    return _CUT_MARK.sub(r"\1", text) if text.endswith(_CUT) else text


def plain_text(text: str) -> str:
    """``text`` without its Markdown marks, line by line."""
    lines = text.split("\n")
    code = table = False
    out = []
    for line, below in zip(lines, [*lines[1:], ""]):
        if _FENCE.match(line) and not _FENCED_LINE.search(line.strip()):
            code, table = not code, False
        elif code:
            out.append(line)
        else:
            table = "|" in line and (table or bool(_TABLE_RULE.fullmatch(below)))
            if not table:
                out.append(_plain(line))
            elif not _TABLE_RULE.fullmatch(line):
                out.append(_plain(_cells(line)))
    return "\n".join(out).strip() or text.strip()


__all__ = ["plain_text"]
