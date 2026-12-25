"""A creature's folder as one hash-verified bundle, and sending it to a machine."""

import base64
import hashlib
import re
from collections.abc import Iterator, Mapping
from pathlib import Path

from kohakuterrarium.laboratory.config import DEFAULT_REQUEST_TIMEOUT_SECONDS
from kohakuterrarium.laboratory.file_limits import MAX_ONESHOT_BYTES
from kohakuterrarium.laboratory.protocols import LabSender
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Base64 and request metadata expand the payload, so the ceiling for one file lies
# below what one request takes.
MAX_BUNDLE_FILE_BYTES = MAX_ONESHOT_BYTES // 2
# How much base64 one request of a bundle carries; a larger one takes several.
REQUEST_CHARS = 4 * 1024 * 1024

_SKIP_NAMES = {".git", "__pycache__", ".DS_Store", ".staging"}

# Path in the bundle -> [sha256, base64].
WireFiles = dict[str, list[str]]


class DeployError(RuntimeError):
    """Raised when a creature bundle cannot be safely deployed."""


class BundleConflictError(DeployError):
    """The folder ``target`` there holds other files under the same names."""

    def __init__(self, message: str, target: str) -> None:
        super().__init__(message)
        self.target = target


def read_folder(root: Path) -> dict[str, bytes]:
    """The files of a folder by portable relative path.

    Repository metadata, caches, and staging state are excluded.
    """
    if not root.exists():
        raise DeployError(f"creature path does not exist: {root}")
    if not root.is_dir():
        raise DeployError(f"creature path is not a directory: {root}")
    files: dict[str, bytes] = {}
    for entry in root.rglob("*"):
        if any(part in _SKIP_NAMES for part in entry.relative_to(root).parts):
            continue
        if entry.is_file():
            files[entry.relative_to(root).as_posix()] = read_file(entry)
    if not files:
        raise DeployError(f"no files found under {root}")
    return files


def read_file(path: Path) -> bytes:
    """The content of ``path``, which must be small enough for one request."""
    if path.stat().st_size > MAX_BUNDLE_FILE_BYTES:
        most = MAX_BUNDLE_FILE_BYTES // 1024
        raise DeployError(
            f"{path} is larger than {most} KB and cannot be sent to another machine."
        )
    return path.read_bytes()


def wire_files(files: Mapping[str, bytes]) -> WireFiles:
    """The files as they travel."""
    return {
        rel: [hashlib.sha256(data).hexdigest(), base64.b64encode(data).decode("ascii")]
        for rel, data in files.items()
    }


def name_of_files(name: str, files: WireFiles) -> str:
    """A folder name for these files, another one whenever one of them changed."""
    plain = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "creature"
    marks = "\n".join(f"{rel} {files[rel][0]}" for rel in sorted(files))
    return f"{plain}-{hashlib.sha256(marks.encode()).hexdigest()[:12]}"


def in_requests(files: WireFiles) -> Iterator[WireFiles]:
    """The files in groups that one request can carry each."""
    group: WireFiles = {}
    chars = 0
    for rel, (digest, data) in files.items():
        if group and chars + len(data) > REQUEST_CHARS:
            yield group
            group, chars = {}, 0
        group[rel] = [digest, data]
        chars += len(data)
    yield group


async def push_bundle(
    sender: LabSender,
    target_node: str,
    name: str,
    files: WireFiles,
    *,
    keep_changed: bool = False,
    timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
) -> str:
    """Put a bundle into the folder ``name`` of a machine; returns its path there.

    The machine rejects files that differ from what the folder holds already.
    They surface as :class:`BundleConflictError`, partial commits and errors there as
    another :class:`DeployError`. With ``keep_changed`` the folder is used as it is
    then: ``name`` stands for these files only, and a creature there changed some.
    """
    target = ""
    for group in in_requests(files):
        try:
            target = await _push(sender, target_node, name, group, timeout)
        except BundleConflictError as exc:
            if not keep_changed:
                raise
            target = exc.target
    return target


async def _push(
    sender: LabSender, target_node: str, name: str, files: WireFiles, timeout: float
) -> str:
    response = await sender.request(
        to_node=target_node,
        namespace="studio.deploy",
        type="push_creature_bundle",
        body={"name": name, "files": files},
        timeout=timeout,
    )
    # The ``error`` of a partial commit is a text, told below with what is missing.
    if isinstance(err := response.get("error"), dict):
        raise DeployError(
            f"deploy to {target_node!r} failed: "
            f"{err.get('kind', 'unknown')} — {err.get('message', '')}"
        )
    conflicts = response.get("conflicts", [])
    if conflicts:
        raise BundleConflictError(
            f"deploy to {target_node!r} aborted; hash conflicts on: {conflicts}",
            str(response.get("target_path") or ""),
        )
    # A partially committed directory is not a valid creature snapshot.
    if response.get("partial"):
        raise DeployError(
            f"deploy to {target_node!r} partial; deployed={response.get('deployed', [])} "
            f"remaining={response.get('remaining', [])}: {response.get('error', '')}"
        )
    target = response.get("target_path")
    if not isinstance(target, str):
        raise DeployError("worker did not return a target_path")
    logger.info(
        "deployed creature %r to %s (%d files, %d new)",
        name,
        target_node,
        len(files),
        len(response.get("deployed", [])),
    )
    return target


__all__ = [
    "MAX_BUNDLE_FILE_BYTES",
    "BundleConflictError",
    "DeployError",
    "WireFiles",
    "in_requests",
    "name_of_files",
    "push_bundle",
    "read_file",
    "read_folder",
    "wire_files",
]
