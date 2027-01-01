"""What a session file may hold as a pickle: data, and nothing that runs."""

import os
import pickle
from collections import Counter, OrderedDict, deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path, PureWindowsPath
from uuid import SafeUUID, UUID

import numpy as np
import pytest
from kohakuvault import Pickle

from kohakuterrarium.api.schemas import (
    FilePartPayload,
    ImagePartPayload,
    TextPartPayload,
)
from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.session.vault.lenient import LenientTable, is_damage
from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.session.vault.pickled import plain_loads

DATA = {
    "set": {"a": {1, 2}},
    "frozen": frozenset("a"),
    "time": [datetime(2026, 1, 2, tzinfo=timezone.utc), timedelta(3)],
    "path": {"a": Path("a/b")},
    "id": UUID(int=5),
    "number": {
        "a": Decimal("1.5"),
        "b": 1 + 2j,
        "c": np.float32(1.5),
        "d": Fraction(1, 3),
    },
    "ordered": OrderedDict(b={1}, a=2),
    "counted": Counter("aab"),
    "windows": PureWindowsPath("C:/a"),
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


def _written_to(module: str, name: str) -> bytes:
    """A value that sets ``there`` on what it asks for."""
    asked = b"".join(
        b"\x8c" + bytes([len(one)]) + one.encode() for one in (module, name)
    )
    return b"\x80\x04" + asked + b"\x93N}\x8c\x05thereK\x01s\x86b."


@pytest.mark.parametrize(
    "thing",
    [Counter, Fraction, type(Path()), PureWindowsPath, UUID, SafeUUID, np.ndarray]
    + [np._core.numeric._frombuffer, TextPartPayload],
    ids=lambda thing: thing.__name__,
)
def test_a_value_writes_to_nothing_that_the_whole_process_has(thing):
    part = pickle.dumps(TextPartPayload(type="text", text="a"))
    # ``pathlib`` has the classes that some versions of Python keep elsewhere.
    module = "pathlib" if "pathlib" in thing.__module__ else thing.__module__
    with pytest.raises(Exception):
        plain_loads(_written_to(module, thing.__name__))
    assert not hasattr(thing, "there")
    assert plain_loads(part) == {"type": "text", "text": "a"}


def test_parts_of_a_message_that_older_kt_saved_as_objects_are_dicts(tmp_path):
    text = {"type": "text", "text": "hi", "mark": {1}}
    picture = {
        "type": "image_url",
        "image_url": {"url": "a.png", "detail": "low"},
        "meta": {"source_type": None, "source_name": "a", "more": 1},
    }
    file = {
        "type": "file",
        "file": {
            "path": None,
            "name": "a",
            "content": "b",
            "mime": None,
            "data_base64": None,
            "encoding": None,
            "is_inline": True,
        },
    }
    models = (TextPartPayload, ImagePartPayload, FilePartPayload)
    plain = [text, picture, file]
    saved = [model(**part) for model, part in zip(models, plain)]
    mark = str(tmp_path / "ran")
    with closing(_table(tmp_path / "s.db")) as table:
        table["a"] = Pickle({"content": saved, "at": timedelta(3)})
        table["b"] = Pickle({"content": saved, "x": _Calls(os.mkdir, mark)})
        read = table["a"]
        assert read == {"content": plain, "at": timedelta(3)}
        assert [type(part) for part in read["content"]] == [dict] * 3
        with pytest.raises(Exception) as refused:
            table["b"]
        assert is_damage(refused.value)
    assert not os.path.exists(mark)


def test_other_programs_of_the_process_keep_their_pickles():
    text = TextPart("a")
    assert pickle.loads(pickle.dumps(text)) == text
