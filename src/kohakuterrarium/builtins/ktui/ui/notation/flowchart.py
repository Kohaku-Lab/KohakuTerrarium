"""Mermaid ``graph`` / ``flowchart`` sources read into nodes and edges, and drawn as lines.

``read`` gives None for a source it does not fully understand: such a diagram is shown as
its source, never half of it.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from rich.cells import cell_len

# a graph with more nodes, or one that goes round, is a list of its edges
MAX_NODES = 10
# lines that fit into a narrow window
COLUMNS = 54
ARROW = " ─→ "

_HEAD = re.compile(r"^\s*(?:graph|flowchart)(?:\s+(?:TB|TD|BT|RL|LR))?\s*;?\s*$")
# styling, which has no place in text
_STYLE = re.compile(r"^(?:style|classDef|class|linkStyle|click|direction)\b")
_ID = re.compile(r"\w[\w.]*(?:-\w[\w.]*)*")
_CLASS = re.compile(r":::[\w-]+")
_SHAPES = (
    ("(((", ")))"),
    ("([", "])"),
    ("[[", "]]"),
    ("[(", ")]"),
    ("((", "))"),
    ("{{", "}}"),
    ("[/", "/]"),
    ("[\\", "\\]"),
    ("[", "]"),
    ("(", ")"),
    ("{", "}"),
    (">", "]"),
)
_LINK = re.compile(
    r"\s*[<ox]?(?:"
    r"--\s+(?P<a>[^|>-][^|>]*?)\s+--+[>ox]?"
    r"|==\s+(?P<b>[^|>=][^|>]*?)\s+==+[>ox]?"
    r"|-\.\s+(?P<c>[^|>]+?)\s+\.-+[>ox]?"
    r"|--+[>ox-]|-\.+-+[>ox]?|==+[>ox=]"
    r")(?:\s*\|(?P<d>[^|]*)\|)?\s*"
)
_BREAK = re.compile(r"<br\s*/?>")


@dataclass
class Flowchart:
    # id → the text of the node, in the order they appear
    nodes: dict[str, str] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)

    def after(self, node: str) -> list[tuple[str, str]]:
        """(edge text, node) for every edge that leaves ``node``."""
        return [(label, to) for start, to, label in self.edges if start == node]

    def starts(self) -> list[str]:
        reached = {to for _, to, _ in self.edges}
        return [n for n in self.nodes if n not in reached]

    def goes_round(self) -> bool:
        left = {n: 0 for n in self.nodes}
        for _, to, _ in self.edges:
            left[to] += 1
        ready = [n for n, count in left.items() if not count]
        done = 0
        while ready:
            done += 1
            for _, to in self.after(ready.pop()):
                left[to] -= 1
                if not left[to]:
                    ready.append(to)
        return done < len(self.nodes)


def _clean(label: str) -> str:
    label = _BREAK.sub(" ", label.strip().strip('"').strip("`"))
    return " ".join(label.split())


class _Reader:
    def __init__(self, line: str, chart: Flowchart):
        self.line, self.chart, self.at = line, chart, 0

    def statement(self) -> bool:
        """``a & b -->|text| c --> d``; False when something else stands there."""
        before = self._nodes()
        while before and self.at < len(self.line):
            link = _LINK.match(self.line, self.at)
            if link is None or link.end() == self.at:
                return False
            self.at = link.end()
            label = _clean(link["a"] or link["b"] or link["c"] or link["d"] or "")
            after = self._nodes()
            if not after:
                return False
            self.chart.edges += [(a, b, label) for a in before for b in after]
            before = after
        return bool(before)

    def _nodes(self) -> list[str]:
        out = []
        while True:
            node = self._node()
            if node is None:
                return []
            out.append(node)
            more = re.compile(r"\s*&\s*").match(self.line, self.at)
            if more is None:
                return out
            self.at = more.end()

    def _node(self) -> str | None:
        found = _ID.match(self.line, self.at)
        if found is None:
            return None
        name, self.at = found.group(), found.end()
        label = None
        for opening, closing in _SHAPES:
            if not self.line.startswith(opening, self.at):
                continue
            start = self.at + len(opening)
            # quoted text may hold the closing mark
            quoted = self.line.startswith('"', start)
            end = self.line.find(('"' if quoted else "") + closing, start + quoted)
            if end < 0:
                return None
            label = _clean(self.line[start : end + quoted])
            self.at = end + quoted + len(closing)
            break
        styled = _CLASS.match(self.line, self.at)
        if styled:
            self.at = styled.end()
        if label or name not in self.chart.nodes:
            self.chart.nodes[name] = label or name
        return name


def read(source: str) -> Flowchart | None:
    lines = [line.split("%%")[0].strip() for line in source.strip().splitlines()]
    lines = [line for line in lines if line]
    if not lines or not _HEAD.match(lines[0]):
        return None
    chart = Flowchart()
    for line in lines[1:]:
        for part in filter(None, (p.strip() for p in line.split(";"))):
            if not _STYLE.match(part) and not _Reader(part, chart).statement():
                return None
    return chart if chart.nodes else None


# -- drawing ------------------------------------------------------------------------------

Runs = list[dict[str, Any]]


def _muted(text: str) -> dict[str, Any]:
    return {"text": text, "tone": "muted"}


def _width(line: Runs) -> int:
    return sum(cell_len(run["text"]) for run in line)


def _drawn(chart: Flowchart, node: str, across: bool, seen: set[str]) -> list[Runs]:
    """``node`` and what follows it: one after another on a line while there is one way on
    (``across``), a branch per line where there are several."""
    name = {"text": chart.nodes[node], "bold": len(chart.after(node)) > 1}
    onward = chart.after(node)
    if node in seen and onward:
        return [[name, _muted(" …")]]  # what follows stands above
    seen.add(node)
    if not onward:
        return [[name]]
    if across and len(onward) == 1:
        ((label, to),) = onward
        link = f" ─ {label}{ARROW}" if label else ARROW
        first, *rest = _drawn(chart, to, across, seen)
        pad = " " * (cell_len(name["text"]) + cell_len(link))
        return [[name, _muted(link), *first], *([_muted(pad), *r] for r in rest)]
    out: list[Runs] = [[name]]
    for i, (label, to) in enumerate(onward):
        last = i == len(onward) - 1
        lead = "╰─" if last else "├─"
        way = [_muted(lead)]
        if label:
            way += [_muted(" "), {"text": label, "tone": "accent"}, _muted(ARROW)]
        else:
            way.append(_muted("→ "))
        first, *rest = _drawn(chart, to, across, seen)
        pad = _width(way) - 1
        out.append([*way, *first])
        out += [[_muted(("  " if last else "│ ")[:1].ljust(pad + 1)), *r] for r in rest]
    return out


def _listed(chart: Flowchart) -> list[Runs]:
    """One line for each edge."""
    lines = []
    for start, to, label in chart.edges:
        note = [_muted(f"   {label}")] if label else []
        nodes = [{"text": chart.nodes[start]}, _muted(" → "), {"text": chart.nodes[to]}]
        lines.append([*nodes, *note])
    joined = {n for edge in chart.edges for n in edge[:2]}
    lines += [[{"text": t}] for n, t in chart.nodes.items() if n not in joined]
    return lines


def draw(chart: Flowchart) -> list[Runs]:
    """The lines of the chart, each as text runs."""
    if len(chart.nodes) > MAX_NODES or chart.goes_round():
        return _listed(chart)
    for across in (True, False):
        seen: set[str] = set()
        lines = [
            line
            for start in chart.starts()
            for line in _drawn(chart, start, across, seen)
        ]
        if max(map(_width, lines)) <= COLUMNS:
            return lines
    return _listed(chart)


__all__ = ["Flowchart", "draw", "read"]
