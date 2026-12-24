"""Wheels made up for a test, for a pip or uv that looks nowhere else."""

import base64
import hashlib
import zipfile
from pathlib import Path


def write_wheel(
    wheel_dir: Path,
    dist_name: str,
    version: str,
    files: dict[str, str],
    *,
    requires: tuple[str, ...] = (),
    tag: str = "py3-none-any",
) -> Path:
    """Write a minimal wheel for a fake dependency package."""
    fn = dist_name.replace("-", "_")
    distinfo = f"{fn}-{version}.dist-info"
    meta = ["Metadata-Version: 2.1", f"Name: {dist_name}", f"Version: {version}"]
    meta += [f"Requires-Dist: {req}" for req in requires]
    entries = dict(files)
    entries[f"{distinfo}/METADATA"] = "\n".join(meta) + "\n"
    entries[f"{distinfo}/WHEEL"] = (
        f"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: {tag}\n"
    )
    records = []
    path = wheel_dir / f"{fn}-{version}-{tag}.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in entries.items():
            data = text.encode("utf-8")
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(data).digest())
                .rstrip(b"=")
                .decode()
            )
            records.append(f"{name},sha256={digest},{len(data)}")
            zf.writestr(name, data)
        records.append(f"{distinfo}/RECORD,,")
        zf.writestr(f"{distinfo}/RECORD", "\n".join(records) + "\n")
    return path
