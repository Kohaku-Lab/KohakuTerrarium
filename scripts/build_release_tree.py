"""Build a release tarball for one (platform, py_abi).

Output: ``dist/kohakuterrarium-<version>-<plat>-py<X.Y>.tar.zst``
(or ``.tar.gz`` when ``--no-zstd``).

The tarball contains:

::

    kohakuterrarium-<version>-<plat>-py<X.Y>/
    ├── site-packages/   ← `pip install kohakuterrarium --target` output
    └── manifest.json    ← {version, build_id, platform, py_abi, sha256, ...}

That's it. No ``scripts/`` directory, no kt shim — the launcher uses
the briefcase-bundled Python directly (``sys.executable``) with
``PYTHONPATH`` pointing at ``site-packages/`` and dispatches into the
framework via ``-m kohakuterrarium.cli``. Shipping shim files would
just add per-platform fragility (PATH lookup, execv-cmd quirks on
Windows) for no benefit on top of what the launcher already has.

Usage::

    python scripts/build_release_tree.py \\
        --version 1.5.1 \\
        --platform linux-x64 \\
        --py-abi cp313 \\
        --channel stable \\
        --out dist/

``--only install`` stops before the tree is checked and packed, ``--only pack``
goes on from there: CI signs the macOS libraries in between.

CI runs this once per matrix cell. Locally you can run it without
``--platform`` / ``--py-abi`` — the script defaults to the current
machine's tags (useful for smoke).
"""

import argparse
import hashlib
import json
import os
import platform as _platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

FILES = "https://files.pythonhosted.org/packages/"

# The oldest glibc a Linux tree runs on (MIN_GLIBC in packaging/terminal/install.sh).
GLIBC_FLOOR = (2, 28)

# A release cannot change its libraries for a package, and kt-agy works with mcp 1.x.
HELD = ("mcp<2",)

# Compiled packages the framework cannot do without; importing them loads their libraries.
NATIVE_MODULES = (
    "bcrypt",
    "pymupdf",
    "jiter",
    "karyo._native",
    "kohakuvault",
    "PIL._imaging",
    "tokenizers",
)


def current_platform_tag() -> str:
    """Return the launcher platform tag for the current host."""
    sysname = sys.platform
    machine = _platform.machine().lower()
    is_arm = machine in ("arm64", "aarch64")
    if sysname.startswith("linux"):
        return "linux-arm64" if is_arm else "linux-x64"
    if sysname == "darwin":
        return "macos-arm64" if is_arm else "macos-x64"
    if sysname == "win32":
        return "win-x64"
    return f"{sysname}-{machine}"


def current_py_abi_tag() -> str:
    """Return the compact interpreter ABI tag for the current Python."""
    impl = "cp" if sys.implementation.name == "cpython" else sys.implementation.name
    major, minor = sys.version_info[:2]
    return f"{impl}{major}{minor}"


def parse_args() -> argparse.Namespace:
    """Parse release-tree build options."""
    p = argparse.ArgumentParser(description="Build a release tarball.")
    p.add_argument("--version", required=True, help="PEP 440 version string.")
    p.add_argument(
        "--platform",
        default=current_platform_tag(),
        help=f"Platform tag (default: {current_platform_tag()}).",
    )
    p.add_argument(
        "--py-abi",
        default=current_py_abi_tag(),
        help=f"Python ABI tag (default: {current_py_abi_tag()}).",
    )
    p.add_argument(
        "--channel",
        default="stable",
        choices=("stable", "beta", "nightly"),
    )
    p.add_argument(
        "--extras",
        default="",
        help=(
            "pip extras to install (comma-separated, '' for none — the "
            "default). The bundled release intentionally omits heavy ML "
            "extras (``[full]`` pulls in sentence-transformers → torch → "
            "nvidia-* on Linux, ~2.5 GB per artifact). Users who want "
            "those install them on demand into the active version tree."
        ),
    )
    p.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "dist",
        help="Output directory for the tarball.",
    )
    p.add_argument(
        "--build-id",
        default=None,
        help="Override the build_id (default: <UTC-timestamp>-<git-sha-short>).",
    )
    p.add_argument(
        "--commit-sha",
        default=None,
        help="Full source commit SHA to record in the release manifest.",
    )
    p.add_argument(
        "--no-zstd",
        action="store_true",
        help="Emit .tar.gz instead of .tar.zst (broader compatibility).",
    )
    p.add_argument(
        "--source",
        default=str(REPO_ROOT),
        help="What to pass to `pip install` (default: the repo root).",
    )
    p.add_argument(
        "--only",
        choices=("install", "pack"),
        help="Do one half: fill the tree, or check and pack the tree that is there.",
    )
    return p.parse_args()


def git_short_sha() -> str:
    """Return a short source revision or a stable no-git fallback."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short=7", "HEAD"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "nogit"


def default_build_id() -> str:
    """Build a UTC timestamp and source-revision identifier."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{ts}-{git_short_sha()}"


def glibc_pip_env(scratch: Path) -> dict[str, str]:
    """Return an environment in which pip refuses wheels built for a newer glibc.

    ``_manylinux`` is the module installers consult for this (PEP 600).
    """
    major, minor = GLIBC_FLOOR
    (scratch / "_manylinux.py").write_text(
        "def manylinux_compatible(major, minor, arch):\n"
        f"    return (major, minor) <= ({major}, {minor})\n",
        encoding="utf-8",
    )
    path = [str(scratch), *filter(None, [os.environ.get("PYTHONPATH")])]
    return {**os.environ, "PYTHONPATH": os.pathsep.join(path)}


def newer_glibc_users(site: Path) -> dict[str, str]:
    """Return the libraries under ``site`` that need a glibc above the floor."""
    found = {}
    for path in sorted(site.rglob("*.so*")):
        if not path.is_file() or path.is_symlink():
            continue
        needed = [
            tuple(int(part) for part in version.split(b"."))
            for version in re.findall(rb"\0GLIBC_(\d+\.\d+)", path.read_bytes())
        ]
        if needed and max(needed) > GLIBC_FLOOR:
            newest = ".".join(str(part) for part in max(needed))
            found[path.relative_to(site).as_posix()] = newest
    return found


def check_tree(site: Path) -> None:
    """Fail the build when the installed tree would not start where it is offered."""
    if sys.platform.startswith("linux"):
        newer = newer_glibc_users(site)
        if newer:
            floor = ".".join(str(part) for part in GLIBC_FLOOR)
            listing = "\n".join(f"  {name}: glibc {v}" for name, v in newer.items())
            raise SystemExit(
                f"[release-tree] these need a glibc newer than {floor}:\n{listing}"
            )
    code = (
        "import importlib, sys\nfor name in sys.argv[1:]: importlib.import_module(name)"
    )
    subprocess.run(
        [sys.executable, "-c", code, "kohakuterrarium.cli", *NATIVE_MODULES],
        check=True,
        env={**os.environ, "PYTHONPATH": str(site), "PYTHONDONTWRITEBYTECODE": "1"},
    )


def _pip_install_to(target: Path, source: str, extras: str, report: Path) -> None:
    """Install the release source and selected extras into a target tree; ``report`` gets
    pip's account of it."""
    spec = source
    if extras:
        spec = f"{source}[{extras}]"
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--compile",
        "--no-warn-script-location",
        "--target",
        str(target),
        "--report",
        str(report),
        spec,
        *HELD,
    ]
    print(f"[release-tree] $ {' '.join(cmd)}", flush=True)
    with tempfile.TemporaryDirectory() as scratch:
        env = glibc_pip_env(Path(scratch)) if sys.platform.startswith("linux") else None
        subprocess.run(cmd, check=True, env=env)


def library_wheels(report: Path) -> list[dict]:
    """The wheels of the libraries in the tree, as the Python index names them.

    The launcher puts the release together from them where its archive does not come
    (``launcher/libraries/wheels.py``). Empty when one is no wheel of the index.
    """
    if not report.is_file():
        return []
    wheels = []
    for one in json.loads(report.read_text(encoding="utf-8"))["install"]:
        if one["metadata"]["name"].lower() == "kohakuterrarium":
            continue
        found = one["download_info"]
        url = found["url"]
        digest = found.get("archive_info", {}).get("hashes", {}).get("sha256")
        if not (url.startswith(FILES) and url.endswith(".whl") and digest):
            print(f"[release-tree] no list of wheels: {url} is not one of the index")
            return []
        wheels.append({"url": url, "sha256": digest, "size": size_of(url)})
    return sorted(wheels, key=lambda wheel: wheel["url"].rpartition("/")[2])


def size_of(url: str) -> int:
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD")) as answer:
        return int(answer.headers["Content-Length"])


def session_format(site: Path) -> int:
    """The format of session files that the installed release writes."""
    said = site / "kohakuterrarium/session/store/lifecycle/version.py"
    found = re.search(
        r"^FORMAT_VERSION\b.*=\s*(\d+)", said.read_text("utf-8"), re.MULTILINE
    )
    if found is None:
        raise SystemExit(f"[release-tree] no FORMAT_VERSION in {said}")
    return int(found[1])


def account_format(site: Path) -> int:
    """The number of the last migration of the accounts that the installed release has."""
    folder = site / "kohakuterrarium/api/auth/migrations"
    numbers = [int(step.name[:3]) for step in folder.glob("[0-9][0-9][0-9]_*.sql")]
    if not numbers:
        raise SystemExit(f"[release-tree] no migrations in {folder}")
    return max(numbers)


def _write_manifest(root: Path, info: dict) -> None:
    """Write the runtime tree's deterministic JSON manifest."""
    (root / "manifest.json").write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _sha256(path: Path) -> str:
    """Return the SHA-256 digest of a release artifact."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def unpacked_bytes(root: Path, block: int = 4096) -> int:
    """What the files of ``root`` take on a disk that gives space in blocks."""
    sizes = (path.stat().st_size for path in root.rglob("*") if path.is_file())
    return sum(-(-size // block) * block for size in sizes)


def _in_whole_seconds(entry: tarfile.TarInfo) -> tarfile.TarInfo:
    """Keep the time as bytecode names it, which takes no header of its own."""
    entry.mtime = int(entry.mtime)
    return entry


def _pack_tarball(root: Path, tarball: Path, *, use_zstd: bool) -> None:
    """Pack ``root``'s **contents** (not ``root`` itself) into a tarball.

    The bytecode of its modules goes with them, so that a first start compiles nothing.

    The launcher extracts straight into ``runtime/versions/<v>/`` and
    expects ``site-packages/`` + ``manifest.json`` at the top level —
    no wrapping directory. Using ``tar.add(str(root), arcname=root.name)``
    would add an extra ``kohakuterrarium-<v>-<plat>-py<X.Y>/`` layer
    that ``smoke_test_tree`` then can't find.
    """
    tarball.parent.mkdir(parents=True, exist_ok=True)
    children = sorted(root.iterdir())
    if use_zstd:
        import zstandard  # Optional unless zstd output is selected.

        with tarball.open("wb") as dst:
            cctx = zstandard.ZstdCompressor(level=19, threads=-1)
            with cctx.stream_writer(dst) as compressor:
                with tarfile.open(fileobj=compressor, mode="w|") as tar:
                    for child in children:
                        tar.add(
                            str(child), arcname=child.name, filter=_in_whole_seconds
                        )
    else:
        with tarfile.open(str(tarball), mode="w:gz", compresslevel=9) as tar:
            for child in children:
                tar.add(str(child), arcname=child.name, filter=_in_whole_seconds)


def main() -> int:
    """Build the installed runtime tree, archive, and publish sidecar."""
    args = parse_args()
    build_id = args.build_id or default_build_id()

    work = REPO_ROOT / "build" / "release-tree"
    root_name = (
        f"kohakuterrarium-{args.version}-{args.platform}-py{_py_minor(args.py_abi)}"
    )
    root = work / root_name
    site = root / "site-packages"
    if args.only != "pack":
        if work.exists():
            shutil.rmtree(work)
        site.mkdir(parents=True)
        _pip_install_to(site, args.source, args.extras, work / "pip-report.json")
        print(f"[release-tree] installed {site}")
    if args.only == "install":
        return 0
    if not site.is_dir():
        raise SystemExit(f"[release-tree] nothing to pack in {site}")
    check_tree(site)

    info = {
        "schema": 1,
        "name": "kohakuterrarium",
        "version": args.version,
        "build_id": build_id,
        "channel": args.channel,
        **({"commit_sha": args.commit_sha} if args.commit_sha else {}),
        "platform": args.platform,
        "py_abi": args.py_abi,
        "session_format": session_format(site),
        "account_format": account_format(site),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _write_manifest(root, info)

    ext = ".tar.gz" if args.no_zstd else ".tar.zst"
    tarball = args.out / f"{root_name}{ext}"
    _pack_tarball(root, tarball, use_zstd=not args.no_zstd)
    info["sha256"] = _sha256(tarball)
    info["size_bytes"] = tarball.stat().st_size
    info["unpacked_bytes"] = unpacked_bytes(root)
    info["wheels"] = library_wheels(work / "pip-report.json")
    # The publish step consumes artifact metadata from an adjacent sidecar.
    sidecar = tarball.with_suffix(tarball.suffix + ".manifest.json")
    sidecar.write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"[release-tree] wrote {tarball} ({info['size_bytes']} bytes)")
    print(f"[release-tree] wrote {sidecar}")
    print(f"[release-tree] sha256={info['sha256']}")
    return 0


def _py_minor(abi: str) -> str:
    """Convert a compact ABI tag such as ``cp313`` to ``3.13``."""
    digits = "".join(ch for ch in abi if ch.isdigit())
    if len(digits) >= 2:
        return f"{digits[0]}.{digits[1:]}"
    return abi


if __name__ == "__main__":
    sys.exit(main())
