"""KT starts with its own modules only: each start of a Python by KT goes by ``own_module``
or ``own_code`` of ``utils/process/interpreter.py``, or says ``-I`` or ``-P`` itself."""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "src" / "kohakuterrarium"
PACKAGING = ROOT / "packaging"

# What runs code of a creature, for which the files beside it are there.
NOT_OURS = {
    "builtins/tools/python.py",
    "computer/linux/hand/scripts.py",
    "computer/macos/hand/scripts.py",
    "computer/windows/hand/programs/scripts.py",
}
_RUNS, _ALONE = {"-m", "-c"}, {"-I", "-P"}
_A_PYTHON = re.compile(r"sys\.executable|python_command\(|\bpython\b|\bPYTHON\b")
# In shell scripts, in installers and in Rust.
_LINE = re.compile(
    r"(?:-m kohaku|\"-m\"(?:\.into\(\))?,\s*\"kohaku|-c (?:\$code|\"import ))"
)


def _bare_starts(text: str) -> list[int]:
    """The lines on which a Python is given ``-m`` or ``-c`` without more."""
    found = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, (ast.List, ast.Tuple)):
            continue
        said = [getattr(one, "value", None) for one in node.elts]
        words = [one for one in said if isinstance(one, str)]
        flag = next((one for one in words if one in _RUNS), None)
        # The flags alone, and a program that is named, such as git or sh.
        if flag is None or _RUNS.issuperset(words) and len(words) == len(said):
            continue
        is_python = bool(_A_PYTHON.search(ast.unparse(node)))
        is_unknown = flag == "-m" and not (isinstance(said[0], str) and said[0] != "-m")
        if (is_python or is_unknown) and not _ALONE.intersection(words):
            found.append(node.lineno)
    return found


def test_the_rule_finds_a_start():
    bare = ('[sys.executable, "-m", x]', 'run([*python_command(), "-c", code])')
    bare += ('[*command, "-m", ENTRY]', '[python, "-X", "utf8", "-c", code]')
    fine = ('[sys.executable, "-I", "-m", x]', '["git", "commit", "-m", x]')
    fine += ("[PYTHON, *own_module(x)]", '["sh", "-c", x]', '{"-m", "-c"}')
    assert [bool(_bare_starts(one)) for one in bare + fine] == [True] * 4 + [False] * 5


def test_every_start_of_a_python_goes_one_way():
    found = {
        f"{name}:{line}"
        for file in SOURCE.rglob("*.py")
        if (name := file.relative_to(SOURCE).as_posix()) not in NOT_OURS
        for line in _bare_starts(file.read_text("utf-8"))
    }
    assert not found


@pytest.mark.parametrize(
    "folder, kinds",
    [
        (SOURCE, (".sh", ".ps1")),
        (PACKAGING / "terminal", (".sh", ".ps1", ".nsi")),
        (PACKAGING / "desktop" / "src-tauri", (".rs", ".wxs", ".nsh")),
    ],
    ids=["scripts", "installers", "app"],
)
def test_so_do_scripts_and_the_app(folder, kinds):
    files = [
        file
        for file in folder.rglob("*")
        if file.suffix in kinds and "target" not in file.parts
    ]
    assert files
    for file in files:
        text = file.read_text("utf-8")
        for start in _LINE.finditer(text):
            before = text[max(0, start.start() - 40) : start.start()]
            line = text.count("\n", 0, start.start()) + 1
            assert re.search(r"-[PI]\b", before), f"{file}:{line}"
