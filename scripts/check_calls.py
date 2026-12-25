"""Find calls and names that do not fit what they are meant for, without running KT.

When one branch changes a function and another one calls it, no text conflicts and often
no test meets the call. Pyright reads the whole source and tells of it. This keeps what
it is sure of: arguments that a function does not take or lacks, names that a module of
KT does not have, and attributes that no class of KT could give the object at hand.
"""

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "kohakuterrarium"
ALLOWLIST = Path(__file__).with_name("check_calls_allowlist.json")
PYRIGHT = "pyright@1.1.400"
RULES = (
    "reportCallIssue",
    "reportUndefinedVariable",
    "reportAttributeAccessIssue",
    "reportMissingImports",
)
# Pyright is not sure of other calls: "No overloads for ..." is mostly noise.
WRONG_CALL = re.compile(r"No parameter named|Expected \d+ positional|Argument missing")
NO_ATTRIBUTE = re.compile(r'Cannot access attribute "(\w+)" for class "(.+?)"')
OF_MODULE = re.compile(rf'"(\w+)" is not a known attribute of module "{PACKAGE}\b')
NO_MODULE = re.compile(rf'Import "({PACKAGE}\b[\w.]*)" could not be resolved')
NO_NAME = re.compile(r'"(\w+)" is unknown import symbol')
DEFERRED = {"deferred", "deferred_module"}


@dataclass(frozen=True, order=True)
class Finding:
    """One place; ``name`` is what does not fit there."""

    file: str
    line: int
    name: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


@dataclass
class _Class:
    bases: set[str] = field(default_factory=set)
    members: set[str] = field(default_factory=set)
    # What the code sees of it is less than what the object has.
    is_protocol: bool = False


class Source:
    """The classes and modules of a source folder, by what is written in them."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.trees = {
            file.relative_to(folder).as_posix(): ast.parse(file.read_bytes())
            for file in sorted((folder / PACKAGE).rglob("*.py"))
            if "web_dist" not in file.parts
        }
        self.classes: dict[str, _Class] = defaultdict(_Class)
        # Attributes that code outside of a class gives its objects.
        self.given: set[str] = set()
        # By file, the attributes that it asks for by name before it uses them.
        self.asked: dict[str, set[str]] = defaultdict(set)
        for file, tree in self.trees.items():
            for node in ast.walk(tree):
                self._note(file, node)
        self._children = defaultdict(set)
        for name, one in self.classes.items():
            for base in one.bases:
                self._children[base].add(name)

    def _note(self, file: str, node: ast.AST) -> None:
        match node:
            case ast.ClassDef():
                self._note_class(node)
            case ast.Attribute(ctx=ast.Store()) if not _is_self(node.value):
                self.given.add(node.attr)
            case ast.Call(func=ast.Name(id=("getattr" | "hasattr" | "setattr") as how)):
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    known = self.given if how == "setattr" else self.asked[file]
                    known.add(node.args[1].value)

    def _note_class(self, node: ast.ClassDef) -> None:
        # Classes of one name count as one, which can only hide a fault.
        one = self.classes[node.name]
        one.bases |= {_last_name(base) for base in node.bases}
        one.is_protocol |= "Protocol" in one.bases
        for inner in node.body:
            match inner:
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                    one.members.add(inner.name)
                case ast.AnnAssign(target=ast.Name(id=name)):
                    one.members.add(name)
                case ast.Assign():
                    names = (n for t in inner.targets for n in ast.walk(t))
                    one.members |= {n.id for n in names if isinstance(n, ast.Name)}
        for inner in ast.walk(node):
            if isinstance(inner, ast.Attribute) and _is_self(inner.value):
                if isinstance(inner.ctx, ast.Store):
                    one.members.add(inner.attr)

    def _related(self, name: str, up: bool) -> set[str]:
        found, left = set(), [name]
        while left:
            if (one := left.pop()) not in found:
                found.add(one)
                left += self.classes[one].bases if up else self._children[one]
        return found

    def may_have(self, file: str, cls: str, attribute: str) -> bool:
        """Whether an object that the code knows as ``cls`` can have ``attribute``.

        A mixin has what the classes it is built into have.
        """
        if attribute in self.given or attribute in self.asked[file]:
            return True
        below = self._related(cls, up=False)
        family = set().union(*(self._related(one, up=True) for one in below))
        if any(self.classes[one].is_protocol for one in self._related(cls, up=True)):
            family = set(self.classes)
        return any(attribute in self.classes[one].members for one in family)

    def module(self, name: str) -> str | None:
        """The file of a module of KT."""
        path = name.replace(".", "/")
        for file in (f"{path}.py", f"{path}/__init__.py"):
            if file in self.trees:
                return file
        return None

    def _names_in(self, file: str) -> set[str]:
        names = set()
        for node in ast.walk(self.trees[file]):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                    names.add(node.name)
                case ast.Import() | ast.ImportFrom():
                    names |= {one.asname or one.name for one in node.names}
                case ast.Name(ctx=ast.Store()):
                    names.add(node.id)
        return names

    def wrong_deferred(self) -> Iterator[Finding]:
        """What ``deferred("module:name")`` names in vain; only its first use would tell."""
        for file, tree in self.trees.items():
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and node.args):
                    continue
                if _last_name(node.func) not in DEFERRED:
                    continue
                target = getattr(node.args[0], "value", None)
                if not isinstance(target, str) or not target.startswith(PACKAGE):
                    continue
                module, _, name = target.partition(":")
                where = self.module(module)
                if where is None:
                    message = f"no module {module}"
                    yield Finding(file, node.lineno, module, message)
                    continue
                names = self._names_in(where)
                first, _, attribute = name.partition(".")
                has = not name or first in names or "__getattr__" in names
                if has and attribute and first in self.classes:
                    has = self.may_have(where, first, attribute)
                if not has:
                    message = f"no {name} in {module}"
                    yield Finding(file, node.lineno, name, message)

    def imports_from_kt(self, file: str, line: int) -> bool:
        return any(
            isinstance(node, ast.ImportFrom)
            and node.lineno <= line <= (node.end_lineno or line)
            and (node.module or "").split(".")[0] == PACKAGE
            for node in ast.walk(self.trees[file])
        )


def _is_self(node: ast.expr) -> bool:
    return isinstance(node, ast.Name) and node.id in ("self", "cls")


def _last_name(node: ast.expr) -> str:
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.Subscript(value=value):
            return _last_name(value)
    return ""


def _is_wrong(source: Source, file: str, line: int, rule: str, message: str) -> str:
    """The name that does not fit, "" for what this does not judge."""
    if rule == "reportUndefinedVariable" or WRONG_CALL.search(message):
        quoted = re.search(r'"(\w+)"', message)
        return quoted[1] if quoted else "arguments"
    if found := OF_MODULE.search(message) or NO_MODULE.search(message):
        return "" if found[1] in source.asked[file] else found[1]
    if found := NO_NAME.search(message):
        return found[1] if source.imports_from_kt(file, line) else ""
    if found := NO_ATTRIBUTE.search(message):
        attribute, shown = found.groups()
        cls = re.sub(r"^type\[|[\[\]*].*$", "", shown)
        is_ours = cls in source.classes
        if is_ours and not source.may_have(file, cls, attribute):
            return f"{cls}.{attribute}"
    return ""


def run_pyright(folder: Path) -> list[dict]:
    """Everything pyright says about the package in ``folder``."""
    npx = shutil.which("npx")
    if npx is None:
        sys.exit("npx is needed, which comes with Node.js")
    config = {
        "include": [f"../{PACKAGE}"],
        "exclude": ["**/web_dist", "**/__pycache__"],
        "extraPaths": [".."],
        "typeCheckingMode": "off",
        "enableTypeIgnoreComments": False,
        "pythonVersion": "3.12",
        # Code for every system is read, whatever this one is.
        "pythonPlatform": "All",
        **dict.fromkeys(RULES, "error"),
    }
    # Pyright takes only paths that are relative to its settings.
    with tempfile.TemporaryDirectory(dir=folder, prefix=".pyright-") as made:
        project = Path(made) / "pyrightconfig.json"
        project.write_text(json.dumps(config), encoding="utf-8")
        command = [npx, "--yes", PYRIGHT, "--project", str(project), "--outputjson"]
        command += ["--pythonpath", sys.executable]
        # Its messages are read here, and it writes them in the language of the system.
        env = {**os.environ, "LC_ALL": "en_US.UTF-8", "LANG": "en_US.UTF-8"}
        done = subprocess.run(command, capture_output=True, encoding="utf-8", env=env)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        sys.exit(f"pyright did not run:\n{done.stdout}\n{done.stderr}")
    if not report["summary"]["filesAnalyzed"]:
        sys.exit(f"pyright read no file in {folder / PACKAGE}")
    return report["generalDiagnostics"]


def findings(folder: Path) -> list[Finding]:
    """What does not fit in the package in ``folder``."""
    source = Source(folder)
    found = set(source.wrong_deferred())
    for one in run_pyright(folder):
        file = Path(one["file"]).resolve().relative_to(folder.resolve()).as_posix()
        line = one["range"]["start"]["line"] + 1
        message = one["message"].split("\n")[0]
        if name := _is_wrong(source, file, line, one.get("rule", ""), message):
            found.add(Finding(file, line, name, message))
    return sorted(found)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    args = parser.parse_args()

    allowed = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    wrong, used = [], set()
    for one in findings(args.source.resolve()):
        key = f"{one.file}:{one.name}"
        used.add(key)
        if key not in allowed:
            wrong.append(one)
    for one in wrong:
        print(one)
    old = sorted(allowed.keys() - used)
    for key in old:
        print(f"{ALLOWLIST.name}: {key} is no finding any more, take it out")
    if wrong:
        print(
            f"\n{len(wrong)} places do not fit. Where the code is right and its types "
            f"say less, make them say it, or add the place to {ALLOWLIST.name}."
        )
    return 1 if wrong or old else 0


if __name__ == "__main__":
    sys.exit(main())
