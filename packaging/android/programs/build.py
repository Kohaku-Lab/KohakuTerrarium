"""Build the loader, bash and git of the APK into ``packaging/android/bin/<abi>/``.

Needs Docker.  The sources are fetched once, checked against ``sources.toml``, and
built in the container of ``build.sh``; ``--fetch`` only fetches them.  Their licences
go into ``bin/licences.json``, which the app shows.  ``--offer`` also packs what a
receiver of the APK may ask for: the sources of the programs, with our changes and
this build.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import fetching  # noqa: E402  (packaging/fetching.py)

BIN_DIR = HERE.parent / "bin"
CACHE = Path.home() / ".cache" / "kohakuterrarium" / "android-programs"
ARCHES = {"arm64-v8a": "aarch64", "x86_64": "x86_64"}


def archive_of(source: dict) -> str:
    """The name of an archive as ``build.sh`` looks for it."""
    ending = source["urls"][0].rpartition(".tar.")[2]
    return f"{source['name'].lower().replace(' ', '')}.tar.{ending}"


def fetch(source: dict, folder: Path) -> Path:
    """The archive of ``source``, from ``folder`` or from one of its addresses, checked."""
    target = folder / archive_of(source)
    if target.is_file():
        # One of another version has the same name.
        if hashlib.sha256(target.read_bytes()).hexdigest() == source["sha256"]:
            return target
    target.write_bytes(fetching.fetch(source["name"], source["urls"], source["sha256"]))
    return target


def pull(registries: list[str], image: str) -> str:
    """Have the image from the first registry that gives it; returns its name there."""
    for round_ in range(fetching.ROUNDS):
        if round_:
            time.sleep(fetching.PAUSE_SECONDS)
        for registry in registries:
            name = f"{registry}:{image}"
            if subprocess.run(["docker", "pull", "--quiet", name]).returncode == 0:
                return name
    raise SystemExit(
        f"alpine:{image} could not be fetched from {', '.join(registries)}"
    )


def build(image: str, abi: str, sources: Path, out: Path) -> None:
    """Build the programs for ``abi`` into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    mounts = {HERE: "/programs:ro", sources: "/sources:ro", out: "/out"}
    volumes = [word for at, to in mounts.items() for word in ("-v", f"{at}:{to}")]
    command = ["docker", "run", "--rm", *volumes, image]
    subprocess.run([*command, "sh", "/programs/build.sh", ARCHES[abi]], check=True)


def licence_of(source: dict, archive: Path) -> dict:
    """What the app says of ``source``, with the texts as its makers ship them."""
    texts = []
    with tarfile.open(archive) as packed:
        folder = packed.next().name.split("/")[0]
        for name in source["texts"]:
            texts.append(packed.extractfile(f"{folder}/{name}").read().decode("utf-8"))
    said = {key: source[key] for key in ("name", "version", "licence")}
    said["url"] = source["urls"][0]
    return {**said, "text": "\n\n".join(text.strip("\n") for text in texts)}


def offer(archives: list[Path], target: Path) -> None:
    """Pack the sources, our changes and the build."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target, "w") as packed:
        for archive in archives:
            packed.add(archive, f"sources/{archive.name}")
        packed.add(HERE, "packaging/android/programs")
        packed.add(fetching.__file__, "packaging/fetching.py")


def main() -> int:
    """Fetch, build and pack as the command line says."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abi", action="append", choices=sorted(ARCHES))
    parser.add_argument("--out", type=Path, default=BIN_DIR)
    parser.add_argument("--sources", type=Path, default=CACHE)
    parser.add_argument("--offer", type=Path, help="write the sources to this .tar")
    parser.add_argument("--fetch", action="store_true", help="only fetch the sources")
    args = parser.parse_args()

    pinned = tomllib.loads((HERE / "sources.toml").read_text(encoding="utf-8"))
    args.sources.mkdir(parents=True, exist_ok=True)
    archives = [fetch(source, args.sources) for source in pinned["source"]]
    if args.fetch:
        return 0
    image = pull(pinned["registries"], pinned["image"])
    for abi in args.abi or ["arm64-v8a"]:
        build(image, abi, args.sources.resolve(), (args.out / abi).resolve())
    licences = [licence_of(*pair) for pair in zip(pinned["source"], archives)]
    text = json.dumps(licences, ensure_ascii=False, indent=1)
    (args.out / "licences.json").write_text(text, encoding="utf-8")
    if args.offer:
        offer(archives, args.offer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
