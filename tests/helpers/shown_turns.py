"""Compare the part of a history that ktui reads through the index with the whole log's."""

from kohakuterrarium.core.conversation.file_note import is_over
from kohakuterrarium.terminal.ktui.history.turns import part_of, read_part

SIZES = (1, 2, 5, None)


def _drawable(events):
    # Diagnostics, which nothing draws, are not read.
    return [e for e in events if e["type"] != "plugin_hook_timing"]


def _same(store, name, events, branches, **which):
    mine = read_part(store, name, branches, **which)
    whole = part_of(events, branches, **which)
    assert mine is not None, which
    assert _drawable(mine.events) == _drawable(whole.events), (branches, which)
    assert (mine.older, mine.begins) == (whole.older, whole.begins), which
    assert mine.versions == whole.versions, (branches, which)
    assert mine.later == whole.later, (branches, which)
    return mine


def assert_index_shows_the_same(store, name, views) -> int:
    """Every way ktui cuts the log of ``name``, on each of ``views``; how many were read."""
    events = [e for e in store.get_events(name) if not is_over(e, None)]
    read = 0
    for branches in views:
        everything = _same(store, name, events, branches)
        for size in SIZES:
            part = _same(store, name, events, branches, turns=size)
            drawn = [part.events]
            while part.older:
                part = _same(
                    store, name, events, branches, turns=size, before=part.begins
                )
                drawn.insert(0, part.events)
                read += 1
            steps = [event for events_ in drawn for event in events_]
            assert _drawable(steps) == _drawable(
                everything.events
            ), "a step left something out"
        for turn in {event.get("turn_index") or 1 for event in everything.events}:
            for keep in (True, False):
                _same(store, name, events, branches, until=(turn, keep), turns=2)
                read += 1
    return read
