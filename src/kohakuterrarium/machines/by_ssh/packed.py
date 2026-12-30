"""This KohakuTerrarium as a wheel for a server, made of the files that run here.

So any KT can bring itself: a release, the one inside an app, and a checkout.
"""

import base64
import hashlib
import importlib.metadata
import io
import re
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import kohakuterrarium
from kohakuterrarium import __version__
from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.file.text.toml import tomllib

NAME = "KohakuTerrarium"
# What only a server with a page or an app needs.
_LEFT_OUT = frozenset(
    {"__pycache__", "web_dist", "app_icons", "bundled_docs", "bundled_packages"}
)
_WHEEL = "Wheel-Version: 1.0\nGenerator: kohakuterrarium\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
_COMMANDS = "[console_scripts]\nkt = kohakuterrarium.__main__:main\nkt-link = kohakuterrarium.link.client:main\n"
_NOT_IN_A_VERSION = re.compile(r"[^A-Za-z0-9.]+")


class NotPackedError(KTError):
    """The KT that runs here cannot be sent."""


@dataclass(frozen=True)
class Packed:
    """``name`` is that of its install: the version, and a mark of what is in it."""

    name: str
    version: str
    file: str
    data: bytes


@lru_cache(maxsize=1)
def packed() -> Packed:
    """The wheel of what runs here (blocking)."""
    root = Path(kohakuterrarium.__file__).parent
    files = {
        f"kohakuterrarium/{one.relative_to(root).as_posix()}": one
        for one in sorted(root.rglob("*"))
        if one.is_file() and _LEFT_OUT.isdisjoint(one.relative_to(root).parts)
    }
    if "kohakuterrarium/__main__.py" not in files:
        raise NotPackedError("the files of this KohakuTerrarium are not on the disk")
    version = _NOT_IN_A_VERSION.sub(".", __version__).strip(".") or "0"
    info = f"kohakuterrarium-{version}.dist-info"
    needs = "".join(f"Requires-Dist: {one}\n" for one in _needs(root))
    texts = {
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {NAME}\nVersion: {version}\n"
        f"Requires-Python: >=3.10\n{needs}",
        f"{info}/WHEEL": _WHEEL,
        f"{info}/entry_points.txt": _COMMANDS,
    }
    mark, record, out = hashlib.sha256(), [], io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as wheel:

        def put(name: str, data: bytes) -> None:
            digest = hashlib.sha256(data).digest()
            mark.update(name.encode() + b"\0" + digest)
            text = base64.urlsafe_b64encode(digest).decode().rstrip("=")
            record.append(f"{name},sha256={text},{len(data)}")
            wheel.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)

        for name, path in files.items():
            put(name, path.read_bytes())
        for name, text in texts.items():
            put(name, text.encode("utf-8"))
        record.append(f"{info}/RECORD,,")
        wheel.writestr(f"{info}/RECORD", "\n".join(record) + "\n")
    return Packed(
        f"{version}-{mark.hexdigest()[:10]}",
        version,
        f"kohakuterrarium-{version}-py3-none-any.whl",
        out.getvalue(),
    )


def _needs(root: Path) -> list[str]:
    """The libraries of KT: as its checkout says, else as its install does."""
    project = root.parents[1] / "pyproject.toml"
    if root.parent.name == "src" and project.is_file():
        said = tomllib.loads(project.read_text(encoding="utf-8"))
        return list(said["project"]["dependencies"])
    try:
        needs = importlib.metadata.requires(NAME) or []
    except importlib.metadata.PackageNotFoundError:
        needs = []
    if not needs:
        raise NotPackedError("it is not known which libraries this KohakuTerrarium has")
    return [one for one in needs if "extra ==" not in one]


__all__ = ["NotPackedError", "Packed", "packed"]
