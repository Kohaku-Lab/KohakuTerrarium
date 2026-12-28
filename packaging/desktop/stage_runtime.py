"""Stage what the Tauri shell bundles: an interpreter, the launcher, a release.

The installed app ships three resource directories next to the executable:

* ``python/``          a relocatable CPython (python-build-standalone)
* ``bootstrap/``       the launcher package plus its few dependencies,
                       enough to install and activate a versioned release tree
* ``bundled-release/`` the release-tree archive the launcher installs on first run

For Windows it also writes ``unpacked-size.nsh``, which setup.exe is built with.

Usage::

    python packaging/desktop/stage_runtime.py --platform win-x64 \\
        --release-dir bundled-release/
"""

import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import fetching  # noqa: E402  (packaging/fetching.py)

REPO_ROOT = HERE.parents[1]
PACKAGE = REPO_ROOT / "src" / "kohakuterrarium"
STAGE = HERE / "stage"
RUNTIME_PIN = HERE / "python-runtime.json"
TAURI_CONF = HERE / "src-tauri" / "tauri.conf.json"

BOOTSTRAP_DEPENDENCIES = (
    *("zstandard", "packaging", "PySocks"),
    "truststore; sys_platform != 'linux'",
)
LAUNCHER_EXCLUDED = frozenset({"android.py"})
RELEASE_GLOB = "kohakuterrarium-*-py{python}.tar.*"


def core_version(version: str) -> str:
    """Return the numeric ``X.Y.Z`` an installer accepts for ``version``."""
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", version)
    if not match:
        raise ValueError(f"cannot parse version {version!r}")
    return ".".join(match.groups())


def project_version() -> str:
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]*)"', text, re.MULTILINE)
    if not match:
        raise ValueError("pyproject.toml has no version line")
    return match.group(1)


def stamp_version(conf_path: Path, version: str) -> str:
    """Write the installer version into the Tauri config and return it."""
    conf = json.loads(conf_path.read_text(encoding="utf-8"))
    conf["version"] = core_version(version)
    conf_path.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")
    return conf["version"]


def point_updates_at(conf_path: Path, feed: str) -> None:
    """Have the app look for its updates at ``feed`` alone, which may be without TLS."""
    conf = json.loads(conf_path.read_text(encoding="utf-8"))
    conf["plugins"]["updater"] |= {
        "endpoints": [feed],
        "dangerousInsecureTransportProtocol": True,
    }
    conf_path.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")


def python_asset(pin: dict, platform: str) -> tuple[str, list[str]]:
    """Return ``(archive name, download URLs)`` of the pinned interpreter."""
    triple = pin["triples"].get(platform)
    if triple is None:
        raise ValueError(f"no pinned interpreter for platform {platform!r}")
    name = f"cpython-{pin['python']}+{pin['tag']}-{triple}-{pin['variant']}.tar.gz"
    file = f"{pin['tag']}/{name.replace('+', '%2B')}"
    return name, [f"{source}/{file}" for source in pin["sources"]]


def download_python(pin: dict, platform: str, destination: Path) -> Path:
    """Download the pinned interpreter archive, checked."""
    name, urls = python_asset(pin, platform)
    archive = destination / name
    archive.write_bytes(fetching.fetch(name, urls, pin["sha256"][platform]))
    return archive


def interpreter_path(root: Path, platform: str) -> Path:
    """Where the staged interpreter executable sits under ``root``."""
    if platform.startswith("win"):
        return root / "python.exe"
    return root / "bin" / "python3"


def library_path(root: Path, python: str, platform: str) -> Path:
    """Where the modules of the staged Python (``3.13``) lie under ``root``."""
    if platform.startswith("win"):
        return root / "Lib"
    return root / "lib" / f"python{python}"


PRUNED = ("test", "idlelib", "turtledemo")
# Windows lists a startup app by the name of its file.
LISTED_PROGRAMS = ("KohakuTerrarium.exe", "KohakuTerrarium worker.exe")


def prune_python(root: Path) -> list[Path]:
    """Remove parts an installed app never runs, static libraries too; return what went.

    Links go too: an installer stores each as one more copy of the file.
    """
    removed = []
    for lib in (root / "Lib", *(root / "lib").glob("python3*")):
        for name in PRUNED:
            target = lib / name
            if target.is_dir():
                shutil.rmtree(target)
                removed.append(target)
    for archive in list(root.rglob("*.a")):
        archive.unlink()
        removed.append(archive)
    for cache in root.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    program = root / "bin" / "python3"
    if program.is_symlink():
        real = program.resolve()
        program.unlink()
        real.rename(program)
    for folder in (root / "bin", root / "lib"):
        for link in folder.glob("*"):
            if link.is_symlink():
                link.unlink()
                removed.append(link)
    return removed


def compile_bytecode(python: Path, *roots: Path) -> None:
    """Write the bytecode of every module under ``roots``, valid whatever the file times.

    Python then writes none of its own: a signed app stays as it was signed, and one in a
    folder its user may not write to does not compile at every start.
    """
    subprocess.run(
        [
            *(str(python), "-m", "compileall", "-q", "-f"),
            *("--invalidation-mode", "unchecked-hash", *map(str, roots)),
        ],
        check=True,
    )


def extract_python(archive: Path, destination: Path) -> Path:
    """Unpack an ``install_only`` archive so the interpreter sits under ``destination``."""
    if destination.exists():
        shutil.rmtree(destination)
    with tempfile.TemporaryDirectory() as scratch:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(scratch, filter="data")
        shutil.move(str(Path(scratch) / "python"), str(destination))
    prune_python(destination)
    windowless = destination / "pythonw.exe"
    if windowless.exists():
        for name in LISTED_PROGRAMS:
            shutil.copy2(windowless, destination / name)
    return destination


def add_cpp_runtime(pin: dict, platform: str, python: Path) -> list[Path]:
    """Put the C++ libraries of Microsoft beside the interpreter of a Windows app.

    The interpreter brings only those of C, and a new Windows has none; packages such
    as pymupdf do not load without them.
    """
    source = pin.get("cpp_runtime", {}).get(platform)
    if source is None:
        return []
    data = fetching.fetch("C++ runtime", [source["url"]], source["sha256"])
    added = []
    with zipfile.ZipFile(io.BytesIO(data)) as wheel:
        for name in wheel.namelist():
            library = name.rpartition("/")[2]
            if not re.fullmatch(r"msvcp140\w*\.dll", library):
                continue
            target = python / library
            if not target.exists():
                target.write_bytes(wheel.read(name))
                added.append(target)
    if python / "msvcp140.dll" not in added:
        raise ValueError("C++ runtime: msvcp140.dll is not in the pinned archive")
    return added


def stage_bootstrap(
    package: Path,
    destination: Path,
    install: bool = True,
    python: Path | str = sys.executable,
) -> Path:
    """Copy the launcher package and install its dependencies beside it.

    Dependencies are installed with ``python`` so their ABI matches the interpreter
    the app ships.
    """
    if destination.exists():
        shutil.rmtree(destination)
    target = destination / "kohakuterrarium"
    target.mkdir(parents=True)
    shutil.copy2(package / "__init__.py", target / "__init__.py")
    shutil.copytree(
        package / "launcher",
        target / "launcher",
        ignore=shutil.ignore_patterns("__pycache__", *LAUNCHER_EXCLUDED),
    )
    if install:
        subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--quiet",
                "--only-binary=:all:",
                "--target",
                str(destination),
                *BOOTSTRAP_DEPENDENCIES,
            ],
            check=True,
        )
    return destination


def python_minor(pin: dict) -> str:
    """``3.13`` of the pinned interpreter: the Python a release beside it is built for."""
    return ".".join(pin["python"].split(".")[:2])


def stage_release(release_dir: Path, destination: Path, python: str) -> list[Path]:
    """Copy the release-tree archive (and its manifest) for ``python`` (``3.13``), which
    the launcher installs."""
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    copied = []
    for source in sorted(release_dir.glob(RELEASE_GLOB.format(python=python))):
        copied.append(Path(shutil.copy2(source, destination / source.name)))
    if not copied:
        raise FileNotFoundError(f"no release for Python {python} in {release_dir}")
    return copied


def write_unpacked_size(bundled: Path, target: Path) -> int:
    """Tell setup.exe how many KB the first start unpacks: setup says what KT needs, not only what it copies."""
    (manifest,) = bundled.glob("*.manifest.json")
    size = json.loads(manifest.read_text(encoding="utf-8"))["unpacked_bytes"]
    target.write_text(f"!define KT_UNPACKED_KB {size // 1024}\n", encoding="utf-8")
    return size // 1024


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--platform", required=True, choices=sorted(_triples()))
    parser.add_argument("--release-dir", type=Path, required=True)
    parser.add_argument("--stage", type=Path, default=STAGE)
    parser.add_argument("--stamp-version", action="store_true")
    parser.add_argument("--update-feed", default="", help="for a build that is tried")
    parser.add_argument("--skip-python", action="store_true")
    args = parser.parse_args(argv)

    pin = json.loads(RUNTIME_PIN.read_text(encoding="utf-8"))
    if not args.skip_python:
        with tempfile.TemporaryDirectory() as scratch:
            archive = download_python(pin, args.platform, Path(scratch))
            extract_python(archive, args.stage / "python")
        add_cpp_runtime(pin, args.platform, args.stage / "python")
    shipped = interpreter_path(args.stage / "python", args.platform)
    stage_bootstrap(
        PACKAGE,
        args.stage / "bootstrap",
        python=shipped if shipped.is_file() else sys.executable,
    )
    if shipped.is_file():
        library = library_path(args.stage / "python", python_minor(pin), args.platform)
        compile_bytecode(shipped, library, args.stage / "bootstrap")
    bundled = args.stage / "bundled-release"
    stage_release(args.release_dir, bundled, python_minor(pin))
    if args.platform.startswith("win"):
        write_unpacked_size(bundled, args.stage / "unpacked-size.nsh")
    if args.stamp_version:
        print("installer version", stamp_version(TAURI_CONF, project_version()))
    if args.update_feed:
        point_updates_at(TAURI_CONF, args.update_feed)
        print("looks for updates at", args.update_feed)
    return 0


def _triples() -> dict:
    return json.loads(RUNTIME_PIN.read_text(encoding="utf-8"))["triples"]


if __name__ == "__main__":
    sys.exit(main())
