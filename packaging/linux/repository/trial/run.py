"""Try the packages and their index in fresh containers, with a throwaway key.

A container each for the tools and for the server that stands in for the site and GitHub
(``serve.py``), then one for every distribution, which goes through ``in_container.sh``:
add the source, install, run, and with ``--newer`` upgrade, refuse a changed index and a
changed package, go back a version, and remove. Needs Docker; nothing leaves the machine
but the downloads of the distributions.

Usage::

    python packaging/linux/repository/trial/run.py --packages dist/3.0.0 --version 3.0.0 \\
        [--newer dist/3.0.1 --newer-version 3.0.1] [--package kt] [--on debian:13 ...]
"""

import argparse
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
HERE = "/repo/packaging/linux/repository"
DISTRIBUTIONS = (
    "ubuntu:22.04",
    "ubuntu:24.04",
    "debian:12",
    "debian:13",
    "fedora:latest",
)
TOOLS = "ubuntu:24.04"

PREPARE = f"""
set -e
export GNUPGHOME=/tmp/key
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 gnupg rpm createrepo-c zstd >/dev/null 2>&1
key=$(python3 {HERE}/keys.py throwaway --home $GNUPGHOME --keyring /tmp/keyring.asc)
index() {{
    python3 {HERE}/build_index.py --packages $1 --tag $2 --suite stable --index $3 \\
        --download-url http://github.test/releases --site-url http://site.test \\
        --keyring /tmp/keyring.asc --key $key
}}
spare=$(gpg --list-keys --with-colons | grep ^fpr | cut -d: -f10 | grep -v $key)
for stage in now newer; do
    [ -d /packages-$stage ] || continue
    # the newer release comes after the first key was lost
    [ $stage = now ] || key=$spare
    mkdir -p /srv/$stage/releases/$stage
    cp /packages-$stage/*.deb /packages-$stage/*.rpm /srv/$stage/releases/$stage/
    if [ $stage = newer ]; then
        cp -r /srv/now/index /srv/newer/index
        cp -r /srv/now/releases/now /srv/newer/releases/now
    fi
    python3 {HERE}/keys.py sign --home $GNUPGHOME --key $key /srv/$stage/releases/$stage/*.rpm
    index /srv/$stage/releases/$stage $stage /srv/$stage/index
done
if [ -d /srv/newer ]; then
    cp -r /srv/newer /srv/bad-signature
    cd /srv/bad-signature/index
    sed -i 's/^Label: .*/Label: Changed/' $(find . -name InRelease -o -name Release)
    sed -i 's/<revision>./<revision>9/' $(find . -name repomd.xml)
    cp -r /srv/newer /srv/bad-list
    cd /srv/bad-list/index
    for list in $(find . -path '*/by-hash/*/*' -o -name 'Packages*' -o -name '*.xml.gz'); do
        printf X | dd of=$list bs=1 seek=100 conv=notrunc status=none
    done
    cp -r /srv/newer /srv/bad-package
    for package in /srv/bad-package/releases/newer/*; do
        printf X | dd of=$package bs=1 seek=$(($(stat -c %s $package) / 2)) conv=notrunc status=none
    done
fi
du -sh /srv/*/index
"""


def docker(*command: object, **options) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *map(str, command)], **options)


def package_version(version: str) -> str:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import build_packages;"
        "print(build_packages.package_version(sys.argv[2]))"
    )
    folder = REPO_ROOT / "packaging" / "linux"
    return subprocess.run(
        [sys.executable, "-c", code, str(folder), version],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--newer", type=Path)
    parser.add_argument("--newer-version")
    parser.add_argument("--package", action="append", help="Default: all there are.")
    parser.add_argument("--on", action="append", help="Images; default: all we name.")
    parser.add_argument("--logs", type=Path, help="Folder for the output of each one.")
    args = parser.parse_args(argv)
    if (args.newer is None) != (args.newer_version is None):
        parser.error("--newer and --newer-version go together")

    name = f"ktpm-{uuid.uuid4().hex[:8]}"
    repo = ["-v", f"{REPO_ROOT.as_posix()}:/repo:ro"]
    mounts = ["-v", f"{args.packages.resolve().as_posix()}:/packages-now:ro"]
    if args.newer:
        mounts += ["-v", f"{args.newer.resolve().as_posix()}:/packages-newer:ro"]
    packages = args.package or ["kt", "kohakuterrarium"]
    failed = []
    try:
        docker("network", "create", name, check=True, stdout=subprocess.DEVNULL)
        docker("volume", "create", name, check=True, stdout=subprocess.DEVNULL)
        docker(
            *("run", "--rm", "--name", f"{name}-tools", *repo, *mounts),
            *("-v", f"{name}:/srv", TOOLS, "bash", "-c", PREPARE),
            check=True,
        )
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            versions = Path(folder)
            (versions / "now").write_text(package_version(args.version))
            newer = package_version(args.newer_version) if args.newer else ""
            (versions / "newer").write_text(newer)
            for image in args.on or DISTRIBUTIONS:
                for package in packages:
                    if not try_one(args, name, repo, versions, image, package):
                        failed.append(f"{package} on {image}")
    finally:
        docker("network", "rm", name, stdout=subprocess.DEVNULL)
        docker("volume", "rm", name, stdout=subprocess.DEVNULL)
    print("failed: " + ", ".join(failed) if failed else "every trial passed")
    return 1 if failed else 0


def try_one(args, name: str, repo: list, versions: Path, image: str, package: str):
    """One distribution with a server of its own; whether it went well."""
    server = f"{name}-server"
    trial = f"{HERE}/trial"
    docker(
        *("run", "-d", "--name", server, "--network", name, *repo),
        *("--network-alias", "site.test", "--network-alias", "github.test"),
        *("-v", f"{name}:/srv:ro", "python:3.13-alpine"),
        *("python", f"{trial}/serve.py", "now", f"{HERE}/redirects.txt"),
        check=True,
        stdout=subprocess.DEVNULL,
    )
    try:
        done = docker(
            *("run", "--rm", "--name", f"{name}-user", "--network", name, *repo),
            *("-v", f"{(versions / 'now').as_posix()}:/srv-now:ro"),
            *("-v", f"{(versions / 'newer').as_posix()}:/srv-newer:ro"),
            *(image, "bash", f"{trial}/in_container.sh"),
            *(package, args.version, args.newer_version or ""),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    finally:
        # Gone when this returns, which --rm does not promise: the next one has its name.
        docker("rm", "-f", server, stdout=subprocess.DEVNULL)
    said = done.stdout.decode(errors="replace")
    if args.logs:
        args.logs.mkdir(parents=True, exist_ok=True)
        log = args.logs / f"{package}-{image.replace(':', '-').replace('/', '-')}.log"
        log.write_text(said, encoding="utf-8")
    good = done.returncode == 0
    lines = said.strip().splitlines()
    print(f"{'ok  ' if good else 'FAIL'} {package} on {image}", flush=True)
    if not good:
        print("\n".join(f"     {line}" for line in lines[-25:]), flush=True)
    return good


if __name__ == "__main__":
    sys.exit(main())
