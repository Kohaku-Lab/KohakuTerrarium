"""The terminal's width decides what stands side by side, and nothing else does: this is the
only place that knows the limits.
"""

# below: one thing at a time; from ``WIDE`` on: room for a third column
NARROW = 100
WIDE = 160

RAIL, SIDE = "rail", "side"
MIN_WIDTH = {RAIL: 14, SIDE: 20}
# KohakuTUI folds panels to a strip, the right one first, before the chat gets narrower
MIN_CHAT = 30


def is_narrow(columns: int) -> bool:
    return columns < NARROW


def is_wide(columns: int) -> bool:
    return columns >= WIDE


def list_columns(columns: int) -> int:
    """The list of a page beside its detail."""
    return 48 if is_wide(columns) else 40


def about_columns(columns: int) -> int:
    """What the Graph page says about its picture, beside it; 0: below it."""
    if is_narrow(columns):
        return 0
    return 60 if is_wide(columns) else 42


def record_columns(columns: int) -> int:
    """A list whose rows are sentences, beside one of them in full."""
    return min(columns // 2, 80)


def panels(columns: int, saved: dict[str, dict]) -> dict[str, dict]:
    """The panels beside the chat, each with its ``width`` and whether it is ``collapsed``.
    ``saved``: what the user made of them (a width replaces the one it starts with)."""
    starts = {}
    if not is_narrow(columns):
        starts[RAIL] = 28 if is_wide(columns) else 24
    if is_wide(columns):
        starts[SIDE] = min(columns * 3 // 10, 64)
    out = {}
    for name, start in starts.items():
        kept = saved.get(name, {})
        width, collapsed = kept.get("width") or start, bool(kept.get("collapsed"))
        out[name] = {"width": width, "collapsed": collapsed}
    return out


def panel_columns(total: int, shown: dict[str, dict]) -> int:
    """The columns the ``shown`` panels take of ``total``, as KohakuTUI lays them out: a divider
    each, and a column of air on each side of the chat."""
    taken = {
        name: 1 if p["collapsed"] else 1 + clamped(name, p["width"], total)
        for name, p in shown.items()
    }
    for name in (SIDE, RAIL):
        if name in taken and total - sum(taken.values()) - len(taken) < MIN_CHAT:
            taken[name] = 1
    return sum(taken.values()) + len(taken)


def clamped(name: str, width: int, total: int) -> int:
    """The width a panel gets when it asks for ``width``."""
    least = MIN_WIDTH[name]
    return max(least, min(width, max(total // 2, least)))
