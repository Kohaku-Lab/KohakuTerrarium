"""Build ``kt-<version>-<platform>``, the ``kt`` that winget and Homebrew install.

The terminal runtime (``build_runtime.py``) with one release tree in ``bundled-release/``
and ``installed-by.json``. The release stays packed and the launcher unpacks it into the
home folder at the first start: winget's folder is so deep that the longest paths of a
release would pass the 260 characters Windows allows, and Homebrew rewrites the libraries
it finds in a package, which some of ours do not survive.

* ``win-x64``: a ``.zip`` with the commands at its top, since winget puts that folder on
  PATH; each one is a small program that starts the ``python/`` beside it
* ``macos-arm64``: a ``.tar.gz``; the formula writes the commands

Usage, on any system::

    python packaging/terminal/build_portable.py --platform win-x64 --version 3.0.0 \\
        --runtime kt-runtime-win-x64.zip --release-tree release-tree/ --out dist/
"""

import argparse
import io
import json
import shutil
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

RUNTIME_PIN = Path(__file__).parents[1] / "desktop" / "python-runtime.json"
MARKS = {
    "win-x64": {"manager": "winget", "package": "KohakuLab.kt"},
    "macos-arm64": {"manager": "brew", "package": "kt"},
}
# the commands of kohakuterrarium.hosting.installs.shims
COMMANDS = {
    "kt": "",
    "kt-ui": "ui",
    "kt-cli": "cli",
    "kt-tui": "tui",
    "kt-link": "link",
}
STARTER = "python/Lib/site-packages/pip/_vendor/distlib/t64.exe"

# What the .cmd wrappers of the one-line install set, for a program that is no script.
MAIN = """\
import os, runpy, sys
here = os.path.dirname(os.path.abspath(sys.argv[0]))
bootstrap = os.path.join(here, "bootstrap")
os.environ.update(
    PYTHONPATH=bootstrap,
    PYTHONNOUSERSITE="1",
    KT_PYTHON=os.path.join(here, "python", "python.exe"),
    KT_BOOTSTRAP_DIR=bootstrap,
    KT_LAUNCHER_TERMINAL="1",
)
sys.path[0] = bootstrap
sys.argv[1:1] = {command!r}.split()
runpy.run_module("kohakuterrarium.launcher", run_name="__main__", alter_sys=True)
"""


def program(starter: bytes, command: str) -> bytes:
    """An .exe that runs ``MAIN`` with the Python in the folder beside it."""
    code = io.BytesIO()
    with zipfile.ZipFile(code, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("__main__.py", MAIN.format(command=command))
    return starter + b"#!<launcher_dir>\\python\\python.exe -s\r\n" + code.getvalue()


def stage(platform: str, root: Path, runtime: Path, release_tree: Path) -> None:
    with tempfile.TemporaryDirectory(dir=root.parent) as scratch:
        if runtime.suffix == ".zip":
            with zipfile.ZipFile(runtime) as archive:
                archive.extractall(scratch)
        else:
            with tarfile.open(runtime) as archive:
                archive.extractall(scratch, filter="tar")
        shutil.move(Path(scratch) / "kt-runtime", root)
    packed = root / "bundled-release"
    packed.mkdir()
    pinned = json.loads(RUNTIME_PIN.read_text(encoding="utf-8"))["python"]
    wanted = f"kohakuterrarium-*-{platform}-py{pinned.rpartition('.')[0]}.tar.*"
    trees = list(release_tree.glob(wanted))
    if sum(not tree.name.endswith(".json") for tree in trees) != 1:
        raise SystemExit(f"expected one {wanted} in {release_tree}, found {trees}")
    for path in trees:
        shutil.copy2(path, packed / path.name)
    if platform == "win-x64":
        starter = (root / STARTER).read_bytes()
        for name, command in COMMANDS.items():
            (root / f"{name}.exe").write_bytes(program(starter, command))
    mark = json.dumps(MARKS[platform])
    (root / "installed-by.json").write_text(mark + "\n", encoding="utf-8")


def pack(platform: str, root: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if platform != "win-x64":
        with tarfile.open(target, "w:gz") as archive:
            archive.add(root, arcname="kt")
        return
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                how = zipfile.ZIP_STORED if path.suffix == ".zst" else None
                archive.write(path, path.relative_to(root).as_posix(), how)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--platform", required=True, choices=MARKS)
    parser.add_argument("--version", required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--release-tree", type=Path, required=True, help="Its folder.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    suffix = "zip" if args.platform == "win-x64" else "tar.gz"
    target = args.out / f"kt-{args.version}-{args.platform}.{suffix}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        root = Path(scratch) / "kt"
        stage(args.platform, root, args.runtime, args.release_tree)
        pack(args.platform, root, target)
    print(f"{target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
