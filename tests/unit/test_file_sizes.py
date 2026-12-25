"""Guard: the size of source files, in statements, and of the folders of tests."""

import ast
import warnings
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "kohakuterrarium"
TESTS = ROOT / "tests"
VSCODE = ROOT / "extensions" / "vscode"

SOFT_CAP_STATEMENTS = 500
HARD_CAP_STATEMENTS = 1000
VSCODE_CAP_LINES = 600
TEST_FOLDER_CAP_FILES = 20


def count_statements(source: str) -> int:
    """Count AST statements, excluding imports and docstrings.

    Blank lines, comments, docstrings and multi-line literals cost nothing, so
    the cap measures logic, not formatting.
    """
    total = 0
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.stmt):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        total += 1
    return total


def test_no_file_is_over_the_cap_of_statements():
    """Over the soft cap warns; over the hard cap fails."""
    over = []
    files = list(SRC.rglob("*.py"))
    assert len(files) > 1000
    for path in files:
        statements = count_statements(path.read_text(encoding="utf-8"))
        told = f"{path.relative_to(SRC).as_posix()} has {statements} statements"
        if statements > HARD_CAP_STATEMENTS:
            over.append(f"{told} (hard max {HARD_CAP_STATEMENTS})")
        elif statements > SOFT_CAP_STATEMENTS:
            warnings.warn(
                f"{told} (soft cap {SOFT_CAP_STATEMENTS}): "
                "keep it only if it is one large coherent unit",
                stacklevel=1,
            )
    assert not over, "\n".join(over)


def test_no_file_of_the_extension_is_over_the_cap_of_lines():
    lines = {
        path.relative_to(VSCODE).as_posix(): len(
            path.read_text(encoding="utf-8").splitlines()
        )
        for folder in ("src", "test")
        for suffix in ("*.js", "*.cjs", "*.mjs")
        for path in (VSCODE / folder).rglob(suffix)
    }
    assert lines
    assert {name: n for name, n in lines.items() if n > VSCODE_CAP_LINES} == {}


def test_folders_of_tests_under_file_cap():
    files = [p for p in TESTS.rglob("*.py") if p.name != "__init__.py"]
    sizes = Counter(p.parent.relative_to(ROOT).as_posix() for p in files)
    large = {name: n for name, n in sizes.items() if n > TEST_FOLDER_CAP_FILES}
    assert not large, "sort these by what they are about"


def test_statement_counter_ignores_docstrings_imports_and_formatting():
    source = (
        '"""Module doc."""\n'
        "import os\n"
        "from sys import path\n"
        "\n"
        "# comment\n"
        "DATA = {\n"
        '    "a": 1,\n'
        '    "b": 2,\n'
        "}\n"
        "\n"
        "def f():\n"
        '    """Doc."""\n'
        "    x = 1\n"
        "    return x\n"
    )
    # DATA assignment, def, x assignment, return
    assert count_statements(source) == 4
