"""Write the ``latest.json`` the desktop shell's updater reads.

The release job runs this over the collected release assets. Each platform entry
points at a signed installer (Windows: the per-user setup executable, macOS: the
app archive, Linux: the AppImage) and carries the signature file's contents.

Usage::

    python packaging/desktop/updater_manifest.py --assets release/ \\
        --base-url https://github.com/<repo>/releases/download/<tag> \\
        --notes-url https://github.com/<repo>/releases/tag/<tag> --out release/latest.json

``--version`` publishes the project's own version (as semver) so nightlies that share an
installer version are told apart; ``--semver`` prints that form, which the shell build records.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PLATFORMS = {
    "windows-x86_64": re.compile(r"^KohakuTerrarium_(\d+\.\d+\.\d+)_x64-setup\.exe$"),
    "darwin-aarch64": re.compile(
        r"^KohakuTerrarium_(\d+\.\d+\.\d+)_aarch64\.app\.tar\.gz$"
    ),
    "linux-x86_64": re.compile(
        r"^KohakuTerrarium_(\d+\.\d+\.\d+)_(?:amd64|x86_64)\.AppImage$"
    ),
    "linux-aarch64": re.compile(
        r"^KohakuTerrarium_(\d+\.\d+\.\d+)_(?:aarch64|arm64)\.AppImage$"
    ),
}


PRE_RELEASE = re.compile(r"^(\d+\.\d+\.\d+)\.?(dev|a|b|rc|alpha|beta)\.?(\d+)")
BEFORE_CANDIDATE = re.compile(r"^(\d+\.\d+\.\d+)rc(\d+)\.dev(\d+)$")


class ManifestError(Exception):
    pass


def semver_of(version: str) -> str:
    """The semantic version of a PEP 440 one: ``2.2.1.dev5`` is ``2.2.1-dev.5``, ``2.2.1`` stays.

    ``3.0.0rc2.dev5`` is ``3.0.0-rc.1.dev.5``, for only so it comes between ``rc1`` and ``rc2``.
    """
    before = BEFORE_CANDIDATE.match(version)
    if before:
        core, number, dev = before.groups()
        return f"{core}-rc.{int(number) - 1}.dev.{dev}"
    pre = PRE_RELEASE.match(version)
    if pre:
        return f"{pre.group(1)}-{pre.group(2)}.{pre.group(3)}"
    core = re.match(r"^(\d+\.\d+\.\d+)", version)
    if not core:
        raise ManifestError(f"cannot parse version {version!r}")
    return core.group(1)


def collect(assets: Path) -> tuple[str, dict[str, dict]]:
    """Return the shared version and the signed asset for each platform."""
    found: dict[str, tuple[str, Path]] = {}
    for path in sorted(assets.iterdir()):
        for platform, pattern in PLATFORMS.items():
            match = pattern.match(path.name)
            if match:
                found[platform] = (match.group(1), path)
    versions = {version for version, _ in found.values()}
    if not found:
        raise ManifestError(f"no updater assets in {assets}")
    if len(versions) != 1:
        raise ManifestError(f"assets disagree on the version: {sorted(versions)}")
    entries = {}
    for platform, (_, path) in found.items():
        signature = path.with_name(path.name + ".sig")
        if not signature.is_file():
            raise ManifestError(f"{path.name} has no signature file")
        entries[platform] = {
            "name": path.name,
            "signature": signature.read_text(encoding="utf-8").strip(),
        }
    return versions.pop(), entries


def build(version: str, entries: dict[str, dict], base_url: str, notes: str) -> dict:
    return {
        "version": version,
        "notes": notes,
        "pub_date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": {
            platform: {
                "signature": entry["signature"],
                "url": f"{base_url.rstrip('/')}/{entry['name']}",
            }
            for platform, entry in entries.items()
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--base-url")
    parser.add_argument("--notes-url", default="")
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--version",
        help="project version to publish instead of the installers' numeric one",
    )
    parser.add_argument(
        "--semver",
        metavar="VERSION",
        help="print the semantic form of VERSION and exit",
    )
    args = parser.parse_args(argv)
    if args.semver:
        print(semver_of(args.semver))
        return 0
    if not (args.assets and args.base_url and args.out):
        parser.error("--assets, --base-url and --out are required")
    version, entries = collect(args.assets)
    if args.version:
        version = semver_of(args.version)
    manifest = build(version, entries, args.base_url, args.notes_url)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"updater manifest for {version}: {', '.join(manifest['platforms'])}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ManifestError as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
