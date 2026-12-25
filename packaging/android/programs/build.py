"""Build the loader, bash and git of the APK into ``packaging/android/bin/<abi>/``.

Needs Docker.  The sources are fetched once, checked against ``sources.toml``, and
built in the container of ``build.sh``.  ``--offer`` also packs what a receiver of
the APK may ask for: the sources of the programs, with our changes and this build.
"""

import argparse
import hashlib
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN_DIR = HERE.parent / "bin"
CACHE = Path.home() / ".cache" / "kohakuterrarium" / "android-programs"
ARCHES = {"arm64-v8a": "aarch64", "x86_64": "x86_64"}


def archive_of(source: dict) -> str:
    """The name of an archive as ``build.sh`` looks for it."""
    ending = ".tar.xz" if source["url"].endswith(".tar.xz") else ".tar.gz"
    return source["name"] + ending


def fetch(source: dict, folder: Path) -> Path:
    """The archive of ``source``, from ``folder`` or from its address, checked."""
    target = folder / archive_of(source)
    if not target.is_file():
        print(f"  fetching {source['url']}")
        request = urllib.request.Request(
            source["url"], headers={"User-Agent": "kohakuterrarium-build"}
        )
        with urllib.request.urlopen(request, timeout=60) as answer:
            target.write_bytes(answer.read())
    found = hashlib.sha256(target.read_bytes()).hexdigest()
    if found != source["sha256"]:
        target.unlink()
        raise SystemExit(f"{source['name']}: sha256 is {found}, not as pinned")
    return target


def build(image: str, abi: str, sources: Path, out: Path) -> None:
    """Build the programs for ``abi`` into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    mounts = {HERE: "/programs:ro", sources: "/sources:ro", out: "/out"}
    volumes = [word for at, to in mounts.items() for word in ("-v", f"{at}:{to}")]
    command = ["docker", "run", "--rm", *volumes, image]
    subprocess.run([*command, "sh", "/programs/build.sh", ARCHES[abi]], check=True)


def offer(archives: list[Path], target: Path) -> None:
    """Pack the sources, our changes and the build."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target, "w") as packed:
        for archive in archives:
            packed.add(archive, f"sources/{archive.name}")
        packed.add(HERE, "programs")


def main() -> int:
    """Fetch, build and pack as the command line says."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abi", action="append", choices=sorted(ARCHES))
    parser.add_argument("--out", type=Path, default=BIN_DIR)
    parser.add_argument("--sources", type=Path, default=CACHE)
    parser.add_argument("--offer", type=Path, help="write the sources to this .tar")
    args = parser.parse_args()

    pinned = tomllib.loads((HERE / "sources.toml").read_text(encoding="utf-8"))
    args.sources.mkdir(parents=True, exist_ok=True)
    archives = [fetch(source, args.sources) for source in pinned["source"]]
    for abi in args.abi or ["arm64-v8a"]:
        build(pinned["image"], abi, args.sources.resolve(), (args.out / abi).resolve())
    if args.offer:
        offer(archives, args.offer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
