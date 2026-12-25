"""The code blocks of the documentation can be used as they are printed.

Every Python piece compiles and finds what it imports from KohakuTerrarium, every
configuration block can be read, and the three languages show the same code.
"""

import ast
import importlib
import json
import re
import textwrap
import tomllib
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml

from tests.helpers.pages import pieces

ROOT = Path(__file__).resolve().parents[3]
PAGES = [ROOT / "README.md", *(ROOT / "docs").rglob("*.md")]
ALLOW_AWAIT = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT
FENCE = re.compile(r"^( *)```(\w+)[^\n]*\n(.*?)^\1```", re.M | re.S)


def blocks(*languages: str) -> Iterator[tuple[str, str, str]]:
    """Every block of one of the languages: where it stands, its language and its text."""
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for found in FENCE.finditer(text):
            if found[2] in languages:
                line = text.count("\n", 0, found.start()) + 1
                where = f"{page.relative_to(ROOT).as_posix()}:{line}"
                yield where, found[2], textwrap.dedent(found[3])


def _missing_imports(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                if name.name.split(".")[0] == "kohakuterrarium":
                    try:
                        importlib.import_module(name.name)
                    except ImportError as e:
                        yield str(e)
        if not isinstance(node, ast.ImportFrom) or node.level or not node.module:
            continue
        if node.module.split(".")[0] != "kohakuterrarium":
            continue
        try:
            module = importlib.import_module(node.module)
        except ImportError as e:
            yield str(e)
            continue
        for name in node.names:
            if name.name != "*" and not hasattr(module, name.name):
                try:
                    importlib.import_module(f"{node.module}.{name.name}")
                except ImportError:
                    yield f"{node.module} has no {name.name}"


def test_python_pieces_compile_and_find_their_imports() -> None:
    wrong = []
    flags = ast.PyCF_ONLY_AST | ALLOW_AWAIT
    for where, _, text in blocks("python", "py"):
        try:
            tree = compile(text, where, "exec", flags=flags)
        except SyntaxError as e:
            wrong.append(f"{where}: line {e.lineno}: {e.msg}")
            continue
        wrong += [f"{where}: {name}" for name in _missing_imports(tree)]
    assert not wrong, "\n".join(wrong)


def test_the_examples_find_what_they_import_from_kt() -> None:
    files = sorted((ROOT / "examples").rglob("*.py"))
    assert len(files) > 40
    wrong = [
        f"{path.relative_to(ROOT).as_posix()}: {name}"
        for path in files
        for name in _missing_imports(ast.parse(path.read_text(encoding="utf-8")))
    ]
    assert not wrong, "\n".join(wrong)


READERS: dict[str, Callable[[str], object]] = {
    "yaml": lambda text: list(yaml.safe_load_all(text)),
    "yml": lambda text: list(yaml.safe_load_all(text)),
    "toml": tomllib.loads,
    "json": json.loads,
}


@pytest.mark.parametrize("language", READERS)
def test_configuration_blocks_can_be_read(language: str) -> None:
    wrong = []
    for where, _, text in blocks(language):
        try:
            READERS[language](text)
        except ValueError as e:
            wrong.append(f"{where}: {e}")
        except yaml.YAMLError as e:
            wrong.append(f"{where}: {e}")
    assert not wrong, "\n".join(wrong)


def _shape(language: str, text: str) -> str:
    """The code without the words in it: its comments and its texts."""
    if language == "python":
        tree = compile(text, "", "exec", ast.PyCF_ONLY_AST | ALLOW_AWAIT)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                node.value = ""
        return ast.dump(tree)
    return repr([_wordless(one) for one in yaml.safe_load_all(text)])


def _wordless(value: object) -> object:
    if isinstance(value, dict):
        return {key: _wordless(one) for key, one in value.items()}
    if isinstance(value, list):
        return [_wordless(one) for one in value]
    return "" if isinstance(value, str) else value


@pytest.mark.parametrize("language", ["zh-TW", "zh-CN"])
def test_a_page_shows_the_same_code_in_each_language(language: str) -> None:
    """``tests/integration/packages/test_pages.py`` runs the English pages only."""
    english = ROOT / "docs" / "en"
    wrong = []
    for page in (ROOT / "docs" / language).rglob("*.md"):
        other = english / page.relative_to(ROOT / "docs" / language)
        if page.name.startswith("release-notes") or not other.exists():
            continue
        here, there = (
            Counter(
                _shape(one.language, one.text)
                for one in pieces(which, "python", "yaml")
            )
            for which in (page, other)
        )
        if here != there:
            more, fewer = (here - there).total(), (there - here).total()
            wrong.append(
                f"{page.relative_to(ROOT)}: {more} blocks differ, {fewer} missing"
            )
    assert not wrong, "\n".join(wrong)
