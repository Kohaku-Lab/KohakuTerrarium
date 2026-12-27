"""Build / refresh the channel manifest from per-tarball sidecar JSONs.

Input: a directory of ``*.tar.zst`` (or ``.tar.gz``) artifacts plus
their ``*.manifest.json`` sidecars (produced by ``build_release_tree.py``).

Output: a single ``<channel>.json`` whose schema matches the launcher's
:func:`launcher.feeds.fetch_manifest` expectations.

CI runs this after the build matrix finishes uploading per-tag
artifacts, then pushes the resulting JSON to the
``manifests-<channel>`` release (a fixed-name release whose assets are
overwritten on every cut).

Usage::

    python scripts/publish_manifest.py \\
        --channel stable \\
        --release-url-prefix https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/v1.5.1 \\
        --artifacts-dir release/ \\
        --previous-manifest previous-stable.json \\
        --out stable.json
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

# The launcher takes the first release of the list, so its own order counts. The file
# needs only the standard library; the package around it is not installed here.
_spec = spec_from_file_location(
    "launcher_versions",
    Path(__file__).parents[1] / "src/kohakuterrarium/launcher/versions.py",
)
_versions = module_from_spec(_spec)
_spec.loader.exec_module(_versions)


FILES = "https://files.pythonhosted.org/packages/"


def parse_args() -> argparse.Namespace:
    """Parse channel manifest publication options."""
    p = argparse.ArgumentParser()
    p.add_argument("--channel", required=True, choices=("stable", "beta", "nightly"))
    p.add_argument(
        "--release-url-prefix",
        required=True,
        help="URL prefix prepended to each artifact basename to form the download URL.",
    )
    p.add_argument(
        "--artifacts-dir",
        type=Path,
        required=True,
        help="Dir containing the tarballs + their .manifest.json sidecars.",
    )
    p.add_argument(
        "--previous-manifest",
        type=Path,
        action="append",
        default=[],
        help="Existing channel manifest to merge into (preserves older releases); "
        "may be given more than once.",
    )
    p.add_argument(
        "--release-notes-url",
        default=None,
        help="Optional URL added to the release entry.",
    )
    p.add_argument(
        "--wheel",
        type=Path,
        default=None,
        help="KohakuTerrarium's own wheel as it goes to PyPI: with it the list says what "
        "each archive is made of.",
    )
    p.add_argument("--out", type=Path, required=True, help="Output JSON path.")
    p.add_argument(
        "--max-releases",
        type=int,
        default=20,
        help="Keep at most N most-recent releases in the manifest.",
    )
    return p.parse_args()


def _load_sidecars(artifacts_dir: Path) -> list[dict]:
    """Load valid release sidecars and report unreadable entries."""
    out: list[dict] = []
    for sidecar in sorted(artifacts_dir.glob("*.manifest.json")):
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"[publish] skipping {sidecar}: {e}", file=sys.stderr)
            continue
        # the archive the sidecar sits beside (``<archive>.manifest.json``)
        data.setdefault("_archive", sidecar.name.removesuffix(".manifest.json"))
        out.append(data)
    return out


def own_wheel(file: Path) -> dict:
    """Where PyPI keeps ``file``: its paths are made of a checksum of the content."""
    data = file.read_bytes()
    path = hashlib.blake2b(data, digest_size=32).hexdigest()
    return {
        "url": f"{FILES}{path[:2]}/{path[2:4]}/{path[4:]}/{file.name}",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }


def _parts(sidecar: dict, wheel: dict | None) -> dict:
    """What the archive is made of, and what its tree says about itself."""
    libraries = sidecar.get("wheels")
    if not (wheel and libraries):
        return {}
    apart = {"sha256", "size_bytes", "wheels", "_archive"}
    about = {name: value for name, value in sidecar.items() if name not in apart}
    return {"wheels": [wheel, *libraries], "about": about}


def _group_into_release(
    sidecars: list[dict], prefix: str, notes: str | None, wheel: dict | None = None
) -> dict:
    """Collapse all per-(plat, abi) sidecars into one release entry."""
    versions = {s.get("version") for s in sidecars}
    if len(versions) != 1:
        raise SystemExit(f"sidecars span multiple versions: {versions}")
    version = next(iter(versions))
    build_ids = {s.get("build_id") for s in sidecars}
    valid_build_ids = sorted(b for b in build_ids if b)
    build_id = valid_build_ids[-1] if valid_build_ids else ""
    commit_shas = sorted({s.get("commit_sha") for s in sidecars if s.get("commit_sha")})
    if len(commit_shas) > 1:
        raise SystemExit(f"sidecars span multiple commit SHAs: {commit_shas}")
    artifacts: list[dict] = []
    for s in sidecars:
        url = _artifact_url(prefix, s)
        artifacts.append(
            {
                "platform": s["platform"],
                "py_abi": s["py_abi"],
                "url": url,
                "sha256": s["sha256"],
                "size_bytes": int(s.get("size_bytes") or 0),
                **_parts(s, wheel),
            }
        )
    artifacts.sort(key=lambda a: (a["platform"], a["py_abi"]))
    release = {
        "version": version,
        "build_id": build_id,
        "release_notes_url": notes,
        "artifacts": artifacts,
    }
    if commit_shas:
        release["commit_sha"] = next(iter(commit_shas))
    return release


def _artifact_url(prefix: str, sidecar: dict) -> str:
    # Artifact naming is deterministic from version, platform, and ABI.
    name = (
        f"kohakuterrarium-{sidecar['version']}-{sidecar['platform']}-py"
        f"{_py_minor(sidecar['py_abi'])}"
    )
    # the archive beside the sidecar decides the suffix (CI publishes zstd)
    archive = sidecar.get("_archive") or ""
    suffix = ".tar.gz" if archive.endswith(".tar.gz") else ".tar.zst"
    return f"{prefix.rstrip('/')}/{name}{suffix}"


def _py_minor(abi: str) -> str:
    """Convert a compact ABI tag such as ``cp313`` to ``3.13``."""
    digits = "".join(ch for ch in abi if ch.isdigit())
    if len(digits) >= 2:
        return f"{digits[0]}.{digits[1:]}"
    return abi


def _order(release: dict) -> tuple:
    return _versions.version_key(release.get("version") or "") or ()


def main() -> int:
    """Merge matrix sidecars into a bounded channel release manifest."""
    args = parse_args()
    sidecars = _load_sidecars(args.artifacts_dir)
    if not sidecars:
        raise SystemExit(f"no sidecars found in {args.artifacts_dir}")
    release = _group_into_release(
        sidecars,
        args.release_url_prefix,
        args.release_notes_url,
        own_wheel(args.wheel) if args.wheel else None,
    )
    if args.channel == "stable" and not _versions.is_final(release["version"]):
        raise SystemExit(f"{release['version']} is a prerelease, stable takes none")

    known: dict[str, dict] = {}
    for path in filter(Path.is_file, args.previous_manifest):
        before = json.loads(path.read_text(encoding="utf-8")).get("releases") or []
        for one in before:
            known.setdefault(one.get("version"), one)
    releases = list(known.values())

    # A version is unique in the feed, and the newest is on top, whenever it was built:
    # ``beta`` holds candidates and releases, and a release before them can come later.
    releases = [r for r in releases if r.get("version") != release["version"]]
    releases.insert(0, release)
    releases.sort(key=_order, reverse=True)
    releases = releases[: args.max_releases]

    manifest = {
        "schema": 1,
        "channel": args.channel,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "releases": releases,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[publish] wrote {args.out} ({len(releases)} releases)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
