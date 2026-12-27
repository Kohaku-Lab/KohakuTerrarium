"""Build the terminal runtime archive the one-line installers download.

One archive per platform, holding what the desktop app ships beside its window:

* ``python/``     the pinned relocatable CPython (``packaging/desktop/python-runtime.json``)
* ``bootstrap/``  the launcher package plus its two pure-Python dependencies

The installers unpack it into ``~/.kohakuterrarium/runtime/terminal/``; the launcher in it
then installs the release tree from the channel feed (``--install``), the same trees the
desktop app uses. Output: ``kt-runtime-<platform>.tar.gz`` (``.zip`` on Windows, which
PowerShell unpacks without tar) and ``<archive>.sha256``.

Beside it the same in two parts, for who does not reach GitHub: ``kt-bootstrap-<platform>``
holds all but the interpreter, and ``kt-parts-<platform>.txt`` names both parts with their
SHA-256, the interpreter by its path at python-build-standalone and its mirrors.

Usage::

    python packaging/terminal/build_runtime.py --platform win-x64 --out dist/terminal/

The bootstrap's dependencies are installed with the staged interpreter, so build each
platform on that platform (as CI does).
"""

import argparse
import hashlib
import json
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent / "desktop"
sys.path.insert(0, str(DESKTOP))

import stage_runtime  # noqa: E402  (the desktop staging helpers, reused as they are)

ARCHIVE_ROOT = "kt-runtime"


def archive_name(platform: str) -> str:
    suffix = "zip" if platform.startswith("win") else "tar.gz"
    return f"kt-runtime-{platform}.{suffix}"


def stage(platform: str, root: Path, python_archive: Path | None = None) -> list[Path]:
    """``root/python`` and ``root/bootstrap`` for ``platform``; ``python_archive`` is a
    local copy of the pinned interpreter archive (else it is downloaded and checked).
    The files that are not of that archive."""
    pin = json.loads(stage_runtime.RUNTIME_PIN.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as scratch:
        archive = python_archive or stage_runtime.download_python(
            pin, platform, Path(scratch)
        )
        stage_runtime.extract_python(archive, root / "python")
        with tarfile.open(archive, "r:gz") as tar:
            brought = {root / name for name in tar.getnames()}
    stage_runtime.add_cpp_runtime(pin, platform, root / "python")
    python = stage_runtime.interpreter_path(root / "python", platform)
    stage_runtime.stage_bootstrap(
        stage_runtime.PACKAGE, root / "bootstrap", python=python
    )
    files = sorted(path for path in root.rglob("*") if not path.is_dir())
    return [path for path in files if path not in brought]


def pack(
    root: Path,
    out: Path,
    platform: str,
    name: str = "",
    files: list[Path] | None = None,
) -> Path:
    """The staged ``root``, or those ``files`` of it, as the platform's archive ``name``
    (entries under ``kt-runtime/``)."""
    out.mkdir(parents=True, exist_ok=True)
    target = out / (name or archive_name(platform))
    if platform.startswith("win"):
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in files or sorted(root.rglob("*")):
                if path.is_file():
                    zf.write(
                        path, f"{ARCHIVE_ROOT}/{path.relative_to(root).as_posix()}"
                    )
    else:
        with tarfile.open(target, "w:gz") as tar:
            for path in files or [root]:
                inside = path.relative_to(root).as_posix()
                tar.add(path, arcname=f"{ARCHIVE_ROOT}/{inside}".removesuffix("/."))
    return target


def digest_of(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def write_text(target: Path, text: str) -> None:
    target.write_text(text, encoding="utf-8", newline="\n")


def pack_parts(root: Path, out: Path, platform: str, files: list[Path]) -> Path:
    """``kt-bootstrap-<platform>`` with ``files``, and the list of both parts."""
    name = archive_name(platform).replace("runtime", "bootstrap")
    bootstrap = pack(root, out, platform, name, files)
    pin = json.loads(stage_runtime.RUNTIME_PIN.read_text(encoding="utf-8"))
    python = f"{pin['tag']}/{stage_runtime.python_asset(pin, platform)[0]}"
    lines = (
        f"{pin['sha256'][platform]}  python  {python.replace('+', '%2B')}",
        f"{digest_of(bootstrap)}  bootstrap  {bootstrap.name}",
    )
    write_text(out / f"kt-parts-{platform}.txt", "\n".join(lines) + "\n")
    return bootstrap


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--platform", required=True, choices=sorted(stage_runtime._triples())
    )
    parser.add_argument("--out", type=Path, default=Path("dist/terminal"))
    parser.add_argument(
        "--python-archive",
        type=Path,
        default=None,
        help="A local copy of the pinned interpreter archive (skips the download).",
    )
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / "stage"
        added = stage(args.platform, root, args.python_archive)
        target = pack(root, args.out, args.platform)
        write_text(
            target.with_name(f"{target.name}.sha256"),
            f"{digest_of(target)}  {target.name}\n",
        )
        pack_parts(root, args.out, args.platform, added)
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
