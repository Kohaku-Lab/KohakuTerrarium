"""What goes into the desktop: complete, with Unix line ends, and importable there."""

import ast
import io
import re
import sys
import tarfile
from fnmatch import fnmatch
from pathlib import Path

import pytest

from kohakuterrarium.computer.linux import bundle


def test_the_recipe_copies_only_files_that_are_sent():
    files = bundle.image_files()
    copied = re.findall(r"^COPY\s+(.+)\s+\S+$", files["Dockerfile"].decode(), re.M)
    names = {name for line in copied for name in line.split() if "--" not in name}
    assert names and names <= set(files)
    assert all(b"\r" not in data for data in files.values())


def test_the_version_changes_with_any_file(monkeypatch):
    before = bundle.image_version()
    files = bundle.image_files()
    monkeypatch.setattr(
        bundle, "image_files", lambda: {**files, "tint2rc": files["tint2rc"] + b"#"}
    )
    assert bundle.image_version() != before


def test_the_hand_imports_only_what_the_desktop_has():
    files = bundle.hand_files()
    own = {name.removesuffix(".py").replace("/", ".") for name in files}
    for name, data in files.items():
        for node in ast.walk(ast.parse(data)):
            if isinstance(node, ast.ImportFrom):
                imported = [node.module]
                if f"{node.module}.__init__" in own:
                    # a name of an empty package is one of its files
                    imported += [f"{node.module}.{one.name}" for one in node.names]
            elif isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            else:
                continue
            for module in imported:
                root = module.split(".")[0]
                assert (
                    module in own
                    or f"{module}.__init__" in own
                    or root in {"PIL", "Xlib"}
                    # the reader is left out where these are missing
                    or (root in {"numpy", "onnxruntime"} and "/reader.py" in name)
                    or root in sys.stdlib_module_names
                ), (name, module)
    # the packages above the hand are empty there, whatever they hold here
    assert files["kohakuterrarium/__init__.py"] == b""
    assert files["kohakuterrarium/computer/__init__.py"] == b""


def test_the_archive_holds_every_file_readable_for_all():
    packed = bundle.packed({"kt/a/b.sh": b"echo"})
    with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
        (entry,) = archive.getmembers()
        assert (entry.name, entry.mode) == ("kt/a/b.sh", 0o755)
        assert archive.extractfile(entry).read() == b"echo"


def test_the_wheel_carries_the_recipe():
    """The plugin is on for everybody and reads these files when it is loaded."""
    tomllib = pytest.importorskip("tomllib")
    project = Path(__file__).parents[4] / "pyproject.toml"
    tools = tomllib.loads(project.read_text(encoding="utf-8"))["tool"]["setuptools"]
    patterns = tools["package-data"]["kohakuterrarium.computer.linux.system"]
    for name in bundle.IMAGE_FILES:
        assert any(fnmatch(name, pattern) for pattern in patterns), name
    assert (bundle.SYSTEM / "__init__.py").is_file()
