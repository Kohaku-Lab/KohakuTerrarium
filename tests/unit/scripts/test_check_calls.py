"""``scripts/check_calls.py``: which words of pyright count, and what it finds itself.

A rule that is too wide lets a call of a function that is gone reach main; one that is
too narrow stops every branch for code that is right.
"""

import pytest

from tests.helpers.scripts import load_script

check = load_script("scripts/check_calls.py")

SOURCE = {
    "__init__.py": "",
    "body.py": """
from typing import Protocol

class Shell(Protocol):
    def show(self): ...

class Walks:
    def walk(self):
        self.pace = 1

class Talks:
    word: str = ""

class Whole(Walks, Talks):
    legs = 2

class Stone:
    pass
""",
    "names.py": """
LAZY = {"body": "x"}

def __getattr__(name):
    return LAZY[name]
""",
    "use.py": """
from kohakuterrarium.body import Gone
from elsewhere import Other
kept = getattr(thing, "maybe", None)
thing.pinned = 1
""",
    "later.py": """
good = deferred("kohakuterrarium.body:Whole.walk")
lazy = deferred("kohakuterrarium.names:body")
no_module = deferred("kohakuterrarium.bodies:Whole")
no_name = deferred("kohakuterrarium.body:Hole")
no_method = deferred("kohakuterrarium.body:Whole.fly")
""",
}


@pytest.fixture
def found(tmp_path, monkeypatch):
    """What is found when pyright says ``message`` of ``line`` of use.py."""
    package = tmp_path / "kohakuterrarium"
    package.mkdir()
    for name, text in SOURCE.items():
        (package / name).write_text(text, encoding="utf-8")

    def find(message, line=5, rule="reportAttributeAccessIssue"):
        place = {"start": {"line": line - 1}}
        said = {"file": str(package / "use.py"), "range": place, "rule": rule}
        monkeypatch.setattr(
            check, "run_pyright", lambda folder: [{**said, "message": message}]
        )
        return [
            (one.line, one.name)
            for one in check.findings(tmp_path)
            if one.file.endswith("use.py")
        ]

    return find


def no_attribute(name, cls):
    return f'Cannot access attribute "{name}" for class "{cls}"\n  is unknown'


@pytest.mark.parametrize(
    ("message", "name"),
    [
        ('No parameter named "past"', "past"),
        ("Expected 2 positional arguments", "arguments"),
        ('Argument missing for parameter "renames"', "renames"),
        ('No overloads for "get" match the provided arguments', None),
        (no_attribute("fly", "Whole"), "Whole.fly"),
        (no_attribute("fly", "Whole*"), "Whole.fly"),
        (no_attribute("fly", "type[Whole]"), "Whole.fly"),
        # A mixin has what the class it is built into has from another one.
        (no_attribute("word", "Walks"), None),
        (no_attribute("legs", "Talks"), None),
        (no_attribute("pace", "Talks"), None),
        (no_attribute("word", "Stone"), "Stone.word"),
        # A protocol says less than its object has, but a name nobody has is wrong.
        (no_attribute("walk", "Shell"), None),
        (no_attribute("fly", "Shell"), "Shell.fly"),
        # The code gives it from outside, or asks first whether it is there.
        (no_attribute("pinned", "Stone"), None),
        (no_attribute("maybe", "Stone"), None),
        (no_attribute("fly", "Popen[bytes]"), None),
        ('"gone" is not a known attribute of module "kohakuterrarium.body"', "gone"),
        ('"geteuid" is not a known attribute of module "os"', None),
        ('Import "kohakuterrarium.soul" could not be resolved', "kohakuterrarium.soul"),
        ('Import "numpy" could not be resolved', None),
    ],
)
def test_what_pyright_says_counts_only_where_it_can_be_sure(found, message, name):
    assert found(message) == ([(5, name)] if name else [])


def test_a_name_that_is_not_defined_counts(found):
    said = found('"path" is not defined', rule="reportUndefinedVariable")
    assert said == [(5, "path")]


def test_only_names_missing_in_our_own_modules_count(found):
    assert found('"Gone" is unknown import symbol', line=2) == [(2, "Gone")]
    assert found('"Other" is unknown import symbol', line=3) == []


def test_what_is_loaded_later_is_looked_up_now(tmp_path):
    package = tmp_path / "kohakuterrarium"
    package.mkdir()
    for name, text in SOURCE.items():
        (package / name).write_text(text, encoding="utf-8")
    wrong = check.Source(tmp_path).wrong_deferred()
    assert [one.line for one in wrong] == [4, 5, 6]
