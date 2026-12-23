"""kt.ui ``chart``: lines, areas and points as a ``Chart``, what compares amounts as ``Bars``
(a radar as grouped bars, a pie as shares from large to small), a heatmap as shaded cells.
"""

from typing import Any

from kohakutui.ui import Bars, Chart, Heatmap, Stack, Text

from kohakuterrarium.builtins.kt_ui.fallback import node_text
from kohakuterrarium.builtins.kt_ui.values import to_display
from kohakuterrarium.builtins.ktui.ui.slot import Slot
from kohakuterrarium.builtins.ktui.ui.values import is_number, items, number, text
from kohakuterrarium.builtins.ktui.words import say

# a hole in the data is a hole in the line
HOLE = float("nan")
PLOTS = ("line", "area", "scatter")
PX_PER_ROW = 25
ROWS = 7


def _rows(pixels: float | None) -> int:
    """A chart height in web pixels (validated >= 80) as terminal rows, 4 to 16."""
    if pixels is None:
        return ROWS
    return max(4, min(16, round(pixels / PX_PER_ROW)))


def _digits(numbers: list[float]) -> int:
    """The decimals it takes to write them, two at most."""
    for digits in (0, 1):
        if all(round(v, digits) == v for v in numbers):
            return digits
    return 2


def _data(raw: Any) -> list[float | None]:
    return [v if is_number(v) else None for v in raw] if isinstance(raw, list) else []


def _chart(parent: Slot, node: dict, scope: dict) -> None:
    series = [
        {"name": to_display(s.get("name") or ""), "data": s.get("data")}
        for s in items(node.get("series"), scope)
        if isinstance(s, dict)
    ]
    if not series:
        parent.add(Text(node_text(node, scope)))
        return
    if len(series) > 1:
        for i, one in enumerate(series):
            one["name"] = one["name"] or say("series {n}", n=i + 1)
    labels = [to_display(v) for v in items(node.get("labels"), scope)]
    title = text(node.get("title"), scope)
    kind = node.get("kind")
    if kind in PLOTS:
        _plot(parent, node, scope, kind, title, labels, series)
        return
    box = parent.add(Stack(gap=0))
    if title:
        box.add(Text(title, bold=True))
    for one in series:
        one["data"] = _data(one["data"])
    if kind == "heatmap":
        _heatmap(box, node, scope, labels, series)
    else:
        _bars(box, node, scope, kind, labels, series)


def _plot(
    parent: Slot,
    node: dict,
    scope: dict,
    kind: str,
    title: str,
    labels: list[str],
    series: list[dict],
) -> None:
    feed: list[dict[str, Any]] = []
    numbers: list[float] = []
    if kind == "scatter":
        for one in series:
            points = _points(one["data"])
            feed.append({one["name"]: points})
            numbers += [v for point in points for v in point]
        labels = []  # x is a measure of its own
    else:
        columns = {one["name"]: _data(one["data"]) for one in series}
        numbers = [v for data in columns.values() for v in data if v is not None]
        feed = [
            {name: [HOLE if v is None else v for v in data]}
            for name, data in columns.items()
        ]
    parent.add(
        Chart(
            label=title,
            mode=None if kind == "line" else kind,
            digits=_digits(numbers),
            height=_rows(number(node.get("height"), scope)),
            y_min=number(node.get("min"), scope),
            y_max=number(node.get("max"), scope),
            labels=labels or None,
            end_labels=True,
            colors="theme",
        ),
        data=feed,
    )


def _points(raw: Any) -> list[list[float]]:
    """``[x, y]`` pairs; a plain number stands at its position."""
    points = []
    for i, item in enumerate(raw if isinstance(raw, list) else []):
        point = item if isinstance(item, list) else [i + 1, item]
        if len(point) == 2 and all(map(is_number, point)):
            points.append(point)
    return points


def _bars(
    box: Slot,
    node: dict,
    scope: dict,
    kind: str,
    labels: list[str],
    series: list[dict],
) -> None:
    high = number(node.get("max"), scope)
    if kind == "gauge":
        first = series[0]
        name = first["name"] or (labels[0] if labels else "")
        series = [{"data": first["data"][:1] or [0]}]
        labels, high = [name], 100 if high is None else high
    width = max(len(one["data"]) for one in series)
    labels = (labels + [str(i + 1) for i in range(len(labels), width)])[:width]
    for one in series:
        one["data"] = [v or 0 for v in one["data"]]
    if kind == "pie":
        shares = sorted(zip(series[0]["data"], labels), key=lambda s: -s[0])
        labels = [label for _, label in shares]
        series = [{"data": [v for v, _ in shares]}]
    box.add(
        Bars(
            labels=labels,
            series=series,
            stacked=kind == "stacked",
            percent=kind == "pie",
            max=high if kind == "gauge" else None,
            digits=_digits([v for one in series for v in one["data"]]),
            gap=1 if len(series) > 1 and kind != "stacked" else 0,
            colors="theme",
        )
    )


def _heatmap(
    box: Slot, node: dict, scope: dict, labels: list[str], series: list[dict]
) -> None:
    rows = [one["data"] for one in series]
    box.add(
        Heatmap(
            columns=labels,
            rows=[one["name"] for one in series],
            values=rows,
            min=number(node.get("min"), scope),
            max=number(node.get("max"), scope),
            digits=_digits([v for row in rows for v in row if v is not None]),
        )
    )


HANDLERS = {"chart": _chart}

__all__ = ["HANDLERS"]
