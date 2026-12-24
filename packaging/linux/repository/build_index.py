"""Write the signed apt and dnf index of one release into the ``package-index`` files.

The index is small text; the packages stay in the GitHub release. apt accepts only paths
below its source, so ``Filename`` names ``pool/<tag>/<file>``, which the site redirects to
the release (``redirects.txt``). dnf takes the address of the release itself.

``--index`` is a checkout of the ``package-index`` branch: earlier versions in it are kept
(``--keep``), so an older one can still be installed by its number.

Usage, on Linux with gpg, dpkg-deb and createrepo_c, the key already in ``GNUPGHOME``::

    python packaging/linux/repository/build_index.py --packages release/ \\
        --download-url https://github.com/<repo>/releases/download --tag v3.0.0 \\
        --suite stable --index package-index/ --keyring keyring.asc --key <fingerprint>
"""

import argparse
import gzip
import hashlib
import lzma
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from email.utils import formatdate
from pathlib import Path

SITE = "https://terrarium.kohaku-lab.org"
SUITES = ("stable", "beta", "nightly")
DEB_ARCHES = ("amd64", "arm64")
RPM_ARCHES = ("x86_64", "aarch64")

COMMON = "http://linux.duke.edu/metadata/common"
REPO = "http://linux.duke.edu/metadata/repo"
RPM_FILES = {
    "primary": COMMON,
    "filelists": "http://linux.duke.edu/metadata/filelists",
    "other": "http://linux.duke.edu/metadata/other",
}


def run(*command: object) -> bytes:
    return subprocess.run(
        [str(part) for part in command], check=True, stdout=subprocess.PIPE
    ).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sign(path: Path, target: Path, key: str, *how: str) -> None:
    run(
        *("gpg", "--batch", "--yes", "--local-user", key, "--digest-algo", "SHA512"),
        *("--armor", "--output", target, *how, path),
    )


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def newest(entries: list, identity, keep: int) -> list:
    """The first ``keep`` versions of every package, each version once."""
    kept, seen = [], {}
    for entry in entries:
        name, version = identity(entry)
        versions = seen.setdefault(name, [])
        if version not in versions and len(versions) < keep:
            versions.append(version)
            kept.append(entry)
    return kept


# ── apt ──────────────────────────────────────────────────────────────


def deb_stanza(package: Path, tag: str) -> str:
    data = package.read_bytes()
    control = run("dpkg-deb", "-f", package).decode()
    return (
        f"{control.rstrip()}\nFilename: pool/{tag}/{package.name}\n"
        f"Size: {len(data)}\nSHA256: {sha256(data)}\n"
    )


def deb_identity(stanza: str) -> tuple[str, str]:
    fields = dict(line.split(": ", 1) for line in stanza.splitlines() if ": " in line)
    return fields["Package"], fields["Version"]


def build_apt(args: argparse.Namespace) -> None:
    suite = args.index / "apt" / "dists" / args.suite
    release = suite / "Release"
    before = release.read_text() if release.is_file() else ""
    listed = []
    for arch in DEB_ARCHES:
        folder = suite / "main" / f"binary-{arch}"
        old = folder / "Packages"
        stanzas = [
            deb_stanza(path, args.tag)
            for path in sorted(args.packages.glob(f"*_{arch}.deb"))
        ]
        if old.is_file():
            stanzas += [part for part in old.read_text().split("\n\n") if part.strip()]
        stanzas = newest(stanzas, deb_identity, args.keep)
        text = "\n".join(stanza.rstrip() + "\n" for stanza in stanzas).encode()
        for name, data in {
            "Packages": text,
            "Packages.gz": gzip.compress(text, 9, mtime=0),
        }.items():
            write(folder / name, data)
            write(folder / "by-hash" / "SHA256" / sha256(data), data)
            path = (folder / name).relative_to(suite).as_posix()
            listed.append(f" {sha256(data)} {len(data)} {path}\n")
        # apt may still hold the Release of the version before
        for held in (folder / "by-hash" / "SHA256").iterdir():
            if held.name not in before and held.name not in "".join(listed):
                held.unlink()
    fields = {
        "Origin": "Kohaku-Lab",
        "Label": "KohakuTerrarium",
        "Suite": args.suite,
        "Codename": args.suite,
        "Date": formatdate(usegmt=True),
        "Architectures": " ".join(DEB_ARCHES),
        "Components": "main",
        "Acquire-By-Hash": "yes",
    }
    said = "".join(f"{name}: {value}\n" for name, value in fields.items())
    write(release, f"{said}SHA256:\n{''.join(listed)}".encode())
    sign(release, suite / "InRelease", args.key, "--clearsign")
    sign(release, suite / "Release.gpg", args.key, "--detach-sign")

    keys = "".join(
        f" {line or '.'}\n" for line in args.keyring.read_text().strip().splitlines()
    )
    write(
        args.index / "apt" / f"{source_name(args.suite)}.sources",
        (
            f"Types: deb\nURIs: {args.site_url}/apt\nSuites: {args.suite}\n"
            f"Components: main\nArchitectures: {' '.join(DEB_ARCHES)}\nSigned-By:\n{keys}"
        ).encode(),
    )


def source_name(suite: str) -> str:
    return "kohakuterrarium" + ("" if suite == "stable" else f"-{suite}")


# ── dnf ──────────────────────────────────────────────────────────────


def unpacked(path: Path) -> bytes:
    match path.suffix:
        case ".gz":
            return gzip.decompress(path.read_bytes())
        case ".xz":
            return lzma.decompress(path.read_bytes())
        case ".zst":
            return run("zstd", "-dc", path)
    return path.read_bytes()


def repo_files(folder: Path) -> dict[str, Path]:
    """The metadata files a repository's ``repomd.xml`` names, by their kind."""
    listing = folder / "repodata" / "repomd.xml"
    if not listing.is_file():
        return {}
    return {
        data.get("type"): folder / data.find(f"{{{REPO}}}location").get("href")
        for data in ET.parse(listing).getroot().iter(f"{{{REPO}}}data")
    }


def rpm_entries(files: dict[str, Path], kind: str) -> list[ET.Element]:
    return list(ET.fromstring(unpacked(files[kind]))) if kind in files else []


def rpm_identity(space: str):
    def identity(package: ET.Element) -> tuple[str, str]:
        version = package.find(f"{{{space}}}version")
        name = package.get("name") or package.findtext(f"{{{space}}}name")
        return name, f"{version.get('ver')}-{version.get('rel')}"

    return identity


def build_rpm(args: argparse.Namespace) -> None:
    for arch in RPM_ARCHES:
        folder = args.index / "rpm" / args.suite / arch
        packages = sorted(args.packages.glob(f"*.{arch}.rpm"))
        with tempfile.TemporaryDirectory() as scratch:
            fresh = Path(scratch)
            for package in packages:
                (fresh / package.name).symlink_to(package.resolve())
            run("createrepo_c", "--quiet", fresh)
            build_rpm_folder(args, folder, repo_files(fresh))
    write(args.index / "rpm" / "key.asc", args.keyring.read_bytes())
    name = source_name(args.suite)
    write(
        args.index / "rpm" / f"{name}.repo",
        (
            f"[{name}]\nname=KohakuTerrarium ({args.suite})\n"
            f"baseurl={args.site_url}/rpm/{args.suite}/$basearch\n"
            "enabled=1\ngpgcheck=1\nrepo_gpgcheck=1\n"
            # the list and its signature may differ for minutes after a release
            "skip_if_unavailable=1\n"
            f"gpgkey={args.site_url}/rpm/key.asc\n"
        ).encode(),
    )


def build_rpm_folder(
    args: argparse.Namespace, folder: Path, fresh: dict[str, Path]
) -> None:
    earlier = repo_files(folder)
    now = int(time.time())
    listing = ET.Element(f"{{{REPO}}}repomd")
    ET.SubElement(listing, f"{{{REPO}}}revision").text = str(now)
    names = set()
    for kind, space in RPM_FILES.items():
        added = rpm_entries(fresh, kind)
        for package in added if kind == "primary" else ():
            location = package.find(f"{{{COMMON}}}location")
            location.set(
                "{http://www.w3.org/XML/1998/namespace}base",
                f"{args.download_url}/{args.tag}/",
            )
        entries = [*added, *rpm_entries(earlier, kind)]
        entries = newest(entries, rpm_identity(space), args.keep)
        root_name = {"primary": "metadata", "other": "otherdata"}.get(kind, kind)
        root = ET.Element(f"{{{space}}}{root_name}", {"packages": str(len(entries))})
        root.extend(entries)
        ET.register_namespace("", space)
        ET.register_namespace("rpm", "http://linux.duke.edu/metadata/rpm")
        text = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        data = gzip.compress(text, 9, mtime=0)
        name = f"{sha256(data)}-{kind}.xml.gz"
        names.add(name)
        write(folder / "repodata" / name, data)
        entry = ET.SubElement(listing, f"{{{REPO}}}data", {"type": kind})
        for tag, value, attributes in (
            ("checksum", sha256(data), {"type": "sha256"}),
            ("open-checksum", sha256(text), {"type": "sha256"}),
            ("location", None, {"href": f"repodata/{name}"}),
            ("timestamp", str(now), {}),
            ("size", str(len(data)), {}),
            ("open-size", str(len(text)), {}),
        ):
            ET.SubElement(entry, f"{{{REPO}}}{tag}", attributes).text = value
    # dnf may still hold the listing of the version before
    names |= {path.name for path in earlier.values()}
    for held in (folder / "repodata").glob("*.xml.gz"):
        if held.name not in names:
            held.unlink()
    ET.register_namespace("", REPO)
    repomd = folder / "repodata" / "repomd.xml"
    write(repomd, ET.tostring(listing, encoding="UTF-8", xml_declaration=True))
    sign(repomd, repomd.with_suffix(".xml.asc"), args.key, "--detach-sign")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--packages", type=Path, required=True, help="Folder of them.")
    parser.add_argument("--download-url", required=True, help="Without the tag.")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--suite", required=True, choices=SUITES)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--keyring", type=Path, required=True, help="Public keys.")
    parser.add_argument("--key", required=True, help="Fingerprint that signs.")
    parser.add_argument("--keep", type=int, default=5, help="Versions of each package.")
    parser.add_argument("--site-url", default=SITE)
    args = parser.parse_args(argv)
    for kind in ("*.deb", "*.rpm"):
        if not any(args.packages.glob(kind)):
            raise SystemExit(f"no {kind} in {args.packages}")
    build_apt(args)
    build_rpm(args)
    size = sum(p.stat().st_size for p in args.index.rglob("*") if p.is_file())
    print(f"[index] {args.suite} {args.tag}: {args.index} holds {size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
