"""Build ``kt-<version>-win-x64-setup.exe``, the ``kt`` that winget installs.

``setup.nsi`` with the terminal runtime (``build_runtime.py``) and one release tree inside.
The folder of the runtime has the name that ``install.ps1`` gives it, so that both find the
runtime of the other one in place.

Usage, on any system with ``makensis``::

    python packaging/terminal/build_setup.py --version 3.0.0 \\
        --runtime kt-runtime-win-x64.zip --release-tree release-tree/ --out dist/
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("setup.nsi")
RUNTIME_PIN = Path(__file__).parents[1] / "desktop" / "python-runtime.json"
PICTURES = Path(__file__).parents[1] / "desktop" / "src-tauri" / "setup" / "pictures"
ICON = Path(__file__).parents[2] / "src" / "kohakuterrarium" / "app_icons" / "app.ico"
PLATFORM = "win-x64"


def file_name(version: str) -> str:
    return f"kt-{version}-{PLATFORM}-setup.exe"


def stage(root: Path, runtime: Path, release_tree: Path) -> str:
    """Lay the files that ``setup.nsi`` packs into ``root``; the checksum of the runtime."""
    with zipfile.ZipFile(runtime) as archive:
        archive.extractall(root)
    digest = hashlib.sha256(runtime.read_bytes()).hexdigest()
    (root / "kt-runtime" / "archive.sha256").write_text(digest, encoding="utf-8")
    pinned = json.loads(RUNTIME_PIN.read_text(encoding="utf-8"))["python"]
    wanted = f"kohakuterrarium-*-{PLATFORM}-py{pinned.rpartition('.')[0]}.tar.*"
    trees = list(release_tree.glob(wanted))
    if sum(not tree.name.endswith(".json") for tree in trees) != 1:
        raise SystemExit(f"expected one {wanted} in {release_tree}, found {trees}")
    (root / "release").mkdir()
    for path in trees:
        shutil.copy2(path, root / "release" / path.name)
    return digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--release-tree", type=Path, required=True, help="Its folder.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--makensis", default="makensis")
    args = parser.parse_args(argv)
    target = args.out.resolve() / file_name(args.version)
    target.parent.mkdir(parents=True, exist_ok=True)
    numbers = re.match(r"\d+\.\d+\.\d+", args.version)[0]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        digest = stage(Path(scratch), args.runtime, args.release_tree)
        defines = {
            "VERSION": args.version,
            "NUMBERS": f"{numbers}.0",
            "ID": digest[:12],
            "ICON": ICON.resolve(),
            "PICTURES": PICTURES.resolve(),
            "OUT": target,
        }
        words = [f"-D{name}={value}" for name, value in defines.items()]
        subprocess.run(
            [args.makensis, "-V2", "-WX", "-NOCD", *words, str(SCRIPT.resolve())],
            cwd=scratch,
            check=True,
        )
    print(f"{target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
