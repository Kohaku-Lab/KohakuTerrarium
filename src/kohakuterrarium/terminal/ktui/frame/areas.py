"""Where everything stands in full screen: a layout for each page, by the columns of the
terminal. This is the only place that knows the limits.
"""

from typing import Any

from kohakutui import Area, Column, Row

from kohakuterrarium.terminal.ktui.words import say

# below: one thing at a time; from ``WIDE`` on: room for a third column
NARROW, WIDE = 100, 160
# the columns beside the conversation, which the user can drag and fold; saved by these names
RAIL, SIDE = "rail", "side"
# what stands above the list of the Debug page; the words beside the picture of the Graph page
VIEWS, ABOUT = "views", "about"
# what is read: the conversation, or what a page shows beside its list
READ = "transcript"
HALF = 0.5

Layouts = dict[int, Column]


def is_narrow(columns: int) -> bool:
    return columns < NARROW


def is_wide(columns: int) -> bool:
    return columns >= WIDE


def chat(kept: dict[str, dict]) -> Layouts:
    """The conversation with its columns. ``kept``: what the user made of them, their ``width``
    and whether they are ``collapsed``."""

    def beside(name: str, title: str, width: int | float, least: int) -> Area:
        own = kept.get(name, {})
        return Area(
            name,
            title=title,
            width=own.get("width") or width,
            min=least,
            max=HALF,
            folds=True,
            folded=bool(own.get("collapsed")),
            aside=True,
        )

    def rail(width: int) -> Area:
        return beside(RAIL, say("Chats"), width, 14)

    def side(width: int | float) -> Area:
        return beside(SIDE, say("Running"), width, 20)

    return {
        0: _screen(_read()),
        NARROW: _screen(rail(24), _read()),
        WIDE: _screen(rail(28), _read(), side(0.3)),
        # three tenths and no more than 64
        214: _screen(rail(28), _read(), side(64)),
    }


def listed(page: str, inside: bool) -> Layouts:
    """The list of ``page``, in an area of that name, and what it is on; a narrow terminal shows
    one of them, the list unless the user went ``inside``."""

    def both(width: int) -> Column:
        rows = Area(page, width=width, min=30, max=HALF, aside=True)
        return _screen(rows, _read())

    return {0: _one(Area(page), inside), NARROW: both(40), WIDE: both(48)}


def records(page: str, inside: bool) -> Layouts:
    """The same with rows that are sentences, and a strip of views above them."""

    def rows(**size: Any) -> Column:
        above = Area(VIEWS, height=1, aside=True)
        return Column(above, Area(page, aside=True), divider=None, **size)

    def both(width: int | float) -> Column:
        return _screen(rows(width=width, min=30, max=HALF), _read())

    return {0: _one(rows(), inside), NARROW: both(HALF), WIDE: both(80)}


def picture() -> Layouts:
    """The Graph page: the picture, and from ``NARROW`` on the words about it."""

    def both(width: int) -> Column:
        words = Area(ABOUT, width=width, min=30, max=HALF, aside=True)
        return _screen(_read(), words)

    return {0: _screen(_read()), NARROW: both(42), WIDE: both(60)}


def _read() -> Column:
    return _over_input(Area(READ))


def _one(rows: Area | Column, inside: bool) -> Column:
    return _screen(_read() if inside else _over_input(rows))


def _over_input(main: Area | Column) -> Column:
    live, bottom = (Area(n, height="content") for n in ("live", "bottom"))
    return Column(main, live, bottom, divider=None)


def _screen(*parts: Area | Column) -> Column:
    row = Row(*parts) if len(parts) > 1 else parts[0]
    return Column(Area("head", height="content"), row, divider=None)
