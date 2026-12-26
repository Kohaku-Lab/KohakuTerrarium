"""Build ``kt-<version>-macos-arm64.tar.gz``, the ``kt`` that Homebrew installs.

The terminal runtime (``build_runtime.py``) with one release tree in ``bundled-release/``
and ``installed-by.json``. The release stays packed and the launcher unpacks it into the
home folder at the first start: Homebrew rewrites the libraries it finds in a package,
which some of ours do not survive. The formula writes the commands.

Usage, on any system::

    python packaging/terminal/build_portable.py --version 3.0.0 \\
        --runtime kt-runtime-macos-arm64.tar.gz --release-tree release-tree/ --out dist/
"""

import argparse
import json
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

RUNTIME_PIN = Path(__file__).parents[1] / "desktop" / "python-runtime.json"
PLATFORM = "macos-arm64"
MARK = {"manager": "brew", "package": "kt"}


def stage(root: Path, runtime: Path, release_tree: Path) -> None:
    with tempfile.TemporaryDirectory(dir=root.parent) as scratch:
        with tarfile.open(runtime) as archive:
            archive.extractall(scratch, filter="tar")
        shutil.move(Path(scratch) / "kt-runtime", root)
    packed = root / "bundled-release"
    packed.mkdir()
    pinned = json.loads(RUNTIME_PIN.read_text(encoding="utf-8"))["python"]
    wanted = f"kohakuterrarium-*-{PLATFORM}-py{pinned.rpartition('.')[0]}.tar.*"
    trees = list(release_tree.glob(wanted))
    if sum(not tree.name.endswith(".json") for tree in trees) != 1:
        raise SystemExit(f"expected one {wanted} in {release_tree}, found {trees}")
    for path in trees:
        shutil.copy2(path, packed / path.name)
    (root / "installed-by.json").write_text(json.dumps(MARK) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--release-tree", type=Path, required=True, help="Its folder.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    target = args.out / f"kt-{args.version}-{PLATFORM}.tar.gz"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        root = Path(scratch) / "kt"
        stage(root, args.runtime, args.release_tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(target, "w:gz") as archive:
            archive.add(root, arcname="kt")
    print(f"{target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
