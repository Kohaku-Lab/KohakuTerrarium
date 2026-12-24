"""The code blocks of the documentation can be used as they are printed.

Every Python piece compiles and finds what it imports from KohakuTerrarium, every
configuration block can be read, and those of a creature are the config of one.
"""

import ast
import importlib
import json
import re
import textwrap
import tomllib
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.core.config.load import build_agent_config

ROOT = Path(__file__).resolve().parents[3]
PAGES = [ROOT / "README.md", *(ROOT / "docs").rglob("*.md")]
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
    flags = ast.PyCF_ONLY_AST | ast.PyCF_ALLOW_TOP_LEVEL_AWAIT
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


# Keys that only the config of a creature has at its top level.
OF_A_CREATURE = {
    *("base_config", "controller", "input", "output", "subagents", "termination"),
    *("compact", "history", "startup_trigger", "tool_format", "tools", "triggers"),
}


def test_the_configs_of_creatures_are_loaded(tmp_path: Path) -> None:
    wrong, read = [], 0
    for where, _, text in blocks("yaml", "yml"):
        for config in yaml.safe_load_all(text):
            if not isinstance(config, dict) or not OF_A_CREATURE & set(config):
                continue
            if "creatures" in config:  # the manifest of a package
                continue
            read += 1
            try:
                build_agent_config({**config, "base_config": None}, tmp_path)
            except Exception as e:
                wrong.append(f"{where}: {type(e).__name__}: {e}")
    assert read > 100
    assert not wrong, "\n".join(wrong)
