"""Unit tests for :mod:`kohakuterrarium.utils.deferred`."""

import importlib
import re
import sys
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.utils.deferred import deferred, lazy_exports, load


@pytest.fixture
def package(tmp_path, monkeypatch):
    """A package ``lazypkg``: ``part`` offers ``add``, ``Box`` and ``broken`` fails."""
    root = tmp_path / "lazypkg"
    root.mkdir()
    (root / "__init__.py").write_text(
        "from kohakuterrarium.utils.deferred import lazy_exports\n"
        "_EXPORTS = {'add': 'lazypkg.part', 'part': 'lazypkg.part',"
        " 'gone': 'lazypkg.part'}\n"
        "__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)\n",
        encoding="utf-8",
    )
    (root / "part.py").write_text(
        "def add(a, b=0):\n    return a + b\n"
        "class Box:\n    @staticmethod\n    def size():\n        return 3\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    yield "lazypkg"
    for name in ("lazypkg", "lazypkg.part"):
        sys.modules.pop(name, None)


def test_a_deferred_function_imports_its_module_when_it_is_called(package):
    add = deferred("lazypkg.part:add")
    assert "lazypkg.part" not in sys.modules
    assert add(1, b=2) == 3
    assert "lazypkg.part" in sys.modules


def test_a_deferred_function_follows_the_name_in_its_module(package, monkeypatch):
    add = deferred("lazypkg.part:add")
    monkeypatch.setattr("lazypkg.part.add", lambda a, b=0: "replaced")
    assert add(1) == "replaced"


def test_load_reaches_into_a_class(package):
    assert load("lazypkg.part:Box.size")() == 3


def test_a_lazy_package_imports_a_part_with_the_first_name_from_it(package):
    module = importlib.import_module(package)
    assert {"add", "part"} <= set(dir(module))
    assert "lazypkg.part" not in sys.modules
    assert module.add(2, b=2) == 4
    assert module.part is sys.modules["lazypkg.part"]
    with pytest.raises(AttributeError, match="nothing"):
        module.nothing
    with pytest.raises(AttributeError, match="gone"):
        module.gone


SOURCE = Path(kohakuterrarium.__file__).parent
TEXTS = {path: path.read_text(encoding="utf-8") for path in SOURCE.rglob("*.py")}
TARGETS = {
    target
    for text in TEXTS.values()
    for target in re.findall(r"\bdeferred\(\s*\"(kohakuterrarium\.[^\"]+)\"", text)
}
LAZY_PACKAGES = [
    ".".join(("kohakuterrarium", *path.parent.relative_to(SOURCE).parts))
    for path, text in TEXTS.items()
    if "lazy_exports(__name__" in text
]


def test_every_deferred_function_of_the_source_exists():
    assert len(TARGETS) > 30
    for target in TARGETS:
        assert callable(load(target)), target


@pytest.mark.parametrize("name", LAZY_PACKAGES)
def test_every_name_a_lazy_package_offers_exists(name):
    module = importlib.import_module(name)
    for exported in module.__all__:
        assert getattr(module, exported) is not None, exported


def test_a_lazy_package_answers_for_unknown_names_like_any_module():
    getter, listing = lazy_exports("kohakuterrarium.utils", {"x": "nowhere"})
    with pytest.raises(AttributeError, match="has no attribute 'y'"):
        getter("y")
    assert "x" in listing()
