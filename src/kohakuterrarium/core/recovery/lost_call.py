"""Finds a tool call that a model wrote in marks which its service did not take for one.

Known are the marks of DeepSeek, Qwen and Hermes, GLM, Kimi, MiniMax, Mistral and those
that Claude is imitated with.
"""

import re

_MARK = re.compile(
    r"</?[|｜]DSML[|｜][^<>\n]*>"
    r"|<[|｜/]{0,2}(?:\w+:)?(?:tool|function)[ _▁]calls?(?:[ _▁][a-z_▁]+)?[|｜]?>"
    r"|<(?:\w+:)?invoke name=[^<>\n]+>|</(?:\w+:)?invoke>"
    r"|<function=[^<>\s]+>"
    r"|\[TOOL_CALLS\]"
)
_CLOSES = re.compile(r"</|<.*end[|｜]>|<\w[^|｜]*[|｜]>")
# Tags inside a call, which other XML has too.
_INNER = re.compile(r"</(?:\w+:)?(?:parameter|function|arg_key|arg_value)>")
# What stands before a call: nothing, a line or a sentence that has ended.
_BEFORE = re.compile(r"(?:\A|\n|[.!?。！？…])[ \t]{0,3}\Z")
# What follows the opening mark: nothing, more marks, JSON, or a name before them.
_BEHIND = re.compile(r"\s*(?:\Z|[<{\[]|[\w.:-]+[ \t]*(?:\Z|[\n<{\[]))")
_FENCED = re.compile(
    r"^ {0,3}(`{3,}|~{3,})[^\n]*(?:\n.*?(?:^ {0,3}\1[`~]*[ \t]*$|\Z)|\Z)",
    re.DOTALL | re.MULTILINE,
)
_IN_LINE = re.compile(r"(`+)[^`\n]+\1")


def ends_in_lost_call(text: str) -> bool:
    """Whether the last thing in an answer is a call, or a rest of one, as plain text.

    Marks in a code block, in a sentence, or with words after them do not count.
    """
    if not _MARK.search(text):
        return False
    text = _IN_LINE.sub("``", _FENCED.sub("", text)).rstrip()
    marks = list(_MARK.finditer(text))
    if not marks:
        return False
    last_line = text[text.rfind("\n") + 1 :]
    if _only_marks(last_line):
        return True
    ends = [m.end() for m in marks if _CLOSES.match(m[0])]
    ends += [m.end() for m in _INNER.finditer(text)]
    last_end = max(ends, default=0)
    return any(
        not _CLOSES.match(mark[0])
        and _BEFORE.search(text, max(0, mark.start() - 5), mark.start())
        and _BEHIND.match(text, mark.end())
        and (last_end <= mark.end() or last_end == len(text))
        for mark in marks
    )


def _only_marks(line: str) -> bool:
    """Whether ``line`` is marks alone, but for what is left of a broken one."""
    if len(line) - len(line.lstrip()) > 3 or not _MARK.search(line):
        return False
    rest = _INNER.sub("", _MARK.sub("", line))
    return not re.search(r"\w", rest)


__all__ = ["ends_in_lost_call"]
