"""A count of the changes to what a model is found by: keys, logins and profiles.

Whoever remembers that no model was found asks again once :func:`count` differs.
Changes made by another process are not counted.
"""

from itertools import count as _numbers

_changes = _numbers(1)
_latest = 0


def note() -> None:
    """A key, a login or a profile was stored, removed or received."""
    global _latest
    _latest = next(_changes)


def count() -> int:
    """How many changes this process has made so far."""
    return _latest
