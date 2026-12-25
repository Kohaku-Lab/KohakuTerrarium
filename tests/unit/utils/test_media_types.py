"""Unit tests for :mod:`kohakuterrarium.utils.media_types`."""

import ast
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.utils import media_types
from kohakuterrarium.utils.media_types import UNKNOWN, media_type
from tests.helpers.system.type_registry import written_types  # noqa: F401

SOURCE = Path(kohakuterrarium.__file__).parent


@pytest.fixture
def first_use():
    media_types._all_types.cache_clear()
    yield
    media_types._all_types.cache_clear()


def test_what_other_programs_registered_changes_nothing(
    written_types, first_use  # noqa: F811
):
    expected = {
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".css": "text/css",
        ".svg": "image/svg+xml",
        ".html": "text/html",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    assert set(expected) == set(written_types)
    assert {suffix: media_type(f"a{suffix}") for suffix in expected} == expected


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("INDEX.JS", "text/javascript"),
        ("vendor/app-abc.min.js", "text/javascript"),
        (Path("some.folder") / "notes.md", "text/markdown"),
        ("data.tar.gz", "application/gzip"),
        ("face.woff2", "font/woff2"),
        ("movie.mov", "video/quicktime"),
        ("LICENSE", UNKNOWN),
        (".js", UNKNOWN),
        ("a.nothing-known", UNKNOWN),
    ],
)
def test_the_last_suffix_decides(name, kind):
    assert media_type(name) == kind


def test_the_caller_says_what_an_unknown_file_is():
    assert media_type("LICENSE", "text/plain") == "text/plain"


def _calls_without_a_type(tree: ast.AST) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", "")) == "FileResponse"
        and "media_type" not in {word.arg for word in node.keywords}
    ]


def _takes_mimetypes(tree: ast.AST) -> bool:
    return any(
        (isinstance(node, ast.Import) and "mimetypes" in {a.name for a in node.names})
        or (isinstance(node, ast.ImportFrom) and node.module == "mimetypes")
        for node in ast.walk(tree)
    )


# The desktop of the machine itself says which program opens a file there.
MAY_TAKE = {"utils/media_types.py", "computer/linux/hand/opening.py"}


def test_no_other_module_lets_the_machine_choose_a_type():
    found = []
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "mimetypes" not in text and "FileResponse" not in text:
            continue
        name = path.relative_to(SOURCE).as_posix()
        tree = ast.parse(text)
        if _takes_mimetypes(tree) and name not in MAY_TAKE:
            found.append(f"{name} imports mimetypes")
        found += [f"{name}:{line} FileResponse" for line in _calls_without_a_type(tree)]
    assert found == []
