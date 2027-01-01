"""Guard: the size of source files, in statements, and of the tests."""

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

# The lines of each folder of tests/unit. Raise one only on purpose, in the commit
# that needs it, and say there why no journey can hold the new tests.
UNIT_LINES = {
    "terrarium": 31_200,
    "core": 28_100,
    "session": 27_400,
    "studio": 28_200,
    "api": 25_200,
    "llm": 19_100,
    "terminal": 14_800,
    "builtins": 14_400,
    "laboratory": 14_700,
    "browser": 10_500,
    "computer": 8_800,
    "cli": 8_300,
    "utils": 7_500,
    "machines": 6_800,
    "modules": 6_100,
    "packaging": 4_000,
    "scripts": 2_950,
    "packages": 2_500,
    "launcher": 2_400,
    "hosting": 2_200,
    "mcp_server": 2_100,
    "all others": 17_200,
}
UNIT_LEEWAY = 1.03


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


def test_the_unit_tests_do_not_grow_back():
    lines = Counter()
    for path in (TESTS / "unit").rglob("*.py"):
        folder = path.relative_to(TESTS / "unit").parts[0]
        lines[
            folder if folder in UNIT_LINES else "all others"
        ] += path.read_bytes().count(b"\n")
    grown = {
        folder: f"{n} lines, {UNIT_LINES[folder]} are planned"
        for folder, n in lines.items()
        if n > UNIT_LINES[folder] * UNIT_LEEWAY
    }
    assert not grown, (
        "tests/unit grew. Add the new behaviour to a journey of tests/integration or "
        "tests/e2e. If no journey can reach it (many cases, lost data, security, wire "
        "formats, races), raise UNIT_LINES in this file and say why in the commit."
    )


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
