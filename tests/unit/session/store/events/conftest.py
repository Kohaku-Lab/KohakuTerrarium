"""The events of a store, watched while they are read and written."""

import pytest


def _nothing(keys):
    pass


class WatchedEvents:
    """The real table; each hook is given the keys that are read or written."""

    def __init__(self, table):
        self.table = table
        self.before_read = self.after_read = _nothing
        self.before_write = self.after_write = _nothing
        self.scans = 0

    def __getattr__(self, name):
        return getattr(self.table, name)

    def keys(self, **kwargs):
        self.scans += 1
        return self.table.keys(**kwargs)

    def __getitem__(self, key):
        return self._read([key], lambda: self.table[key])

    def get_many(self, keys, default=None):
        return self._read(keys, lambda: self.table.get_many(keys, default))

    def _read(self, keys, read):
        self.before_read(keys)
        rows = read()
        self.after_read(keys)
        return rows

    def __setitem__(self, key, value):
        self.before_write([key])
        self.table[key] = value
        self.after_write([key])


@pytest.fixture
def watch():
    """Watch the events of a store until the test ends."""
    watched = []

    def watch(store):
        table = store.events
        store.events = WatchedEvents(table)
        watched.append((store, table))
        return store.events

    yield watch
    for store, table in watched:
        store.events = table
