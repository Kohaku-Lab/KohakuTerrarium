"""What a session file may hold as a pickle: data, and nothing that runs."""

import os
import pickle
from collections import OrderedDict, deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import numpy as np
import pytest
from kohakuvault import Pickle

from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.session.vault.lenient import LenientTable, is_damage
from kohakuterrarium.session.vault.library import KVault

DATA = {
    "set": {"a": {1, 2}},
    "frozen": frozenset("a"),
    "time": [datetime(2026, 1, 2, tzinfo=timezone.utc), timedelta(3)],
    "path": {"a": Path("a/b")},
    "id": UUID(int=5),
    "number": {"a": Decimal("1.5"), "b": 1 + 2j, "c": np.float32(1.5)},
    "ordered": OrderedDict(b={1}, a=2),
    "bytes": {"a": bytearray(b"x"), "b": deque([1])},
}


class _Calls:
    def __init__(self, function, *args):
        self.call = function, args

    def __reduce__(self):
        return self.call


def _table(path) -> KVault:
    table = KVault(str(path), table="t")
    table.enable_auto_pack()
    return table


def test_a_value_that_runs_something_is_a_damaged_row(tmp_path):
    mark = str(tmp_path / "ran")
    hidden = np.empty(1, dtype=object)
    hidden[0] = _Calls(os.mkdir, mark)
    harm = {
        "call": _Calls(os.mkdir, mark),
        "inside": {"a": [_Calls(os.mkdir, mark)]},
        "eval": _Calls(eval, f"__import__('os').mkdir({mark!r})"),
        "array": hidden,
        "scalar": _Calls(
            np._core.multiarray.scalar, np.dtype(object), pickle.dumps(hidden[0])
        ),
        "object": TextPart("a"),
    }
    with closing(_table(tmp_path / "s.db")) as table:
        for key, value in harm.items():
            table[key] = Pickle(value)
        for key, value in DATA.items():
            table[key] = Pickle(value)
        for key in harm:
            with pytest.raises(Exception) as refused:
                table[key]
            assert is_damage(refused.value), key
        read = {key.decode(): value for key, value in read_prefix(table)}
        assert repr(read) == repr(dict(sorted(DATA.items())))
        assert dict(LenientTable(table).items()).keys() == {k.encode() for k in DATA}
    assert not os.path.exists(mark)


def test_other_programs_of_the_process_keep_their_pickles():
    text = TextPart("a")
    assert pickle.loads(pickle.dumps(text)) == text
