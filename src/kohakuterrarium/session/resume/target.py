"""Resolve retired session files only when resuming execution."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.files import same_session
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.repair.check import looks_broken
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    archive_family,
)
from kohakuterrarium.session.vault.apart.program import is_corruption
from kohakuterrarium.session.vault.lenient import is_damage
from kohakuterrarium.utils.deferred import deferred

# Only a resume that opens the file mends it.
mend_if_broken = deferred("kohakuterrarium.session.repair.mend:mend_if_broken")

SUCCESSOR_KEY = "resume_successor"


def merged_into(meta: Mapping[str, Any]) -> Path | None:
    """The file that continues a session since it was merged, once that is complete."""
    marker = meta.get(SUCCESSOR_KEY)
    if not isinstance(marker, dict) or marker.get("kind") != "merge":
        return None
    match marker.get("state"), marker.get("targets"):
        case "ready", [{"path": str(path)}] if path:
            return Path(path)
    return None


def noted_file(path: str | Path, folder: Path) -> Path:
    """Where the session at ``path`` is, by what one in ``folder`` noted.

    That is ``path``, or beside the other one when both were moved since.
    """
    noted = folder / path
    beside = folder / noted.name
    return noted if archive_family(noted) or not archive_family(beside) else beside


def current_file(path: str | Path) -> Path:
    """The newest file this version can read of the session at ``path``.

    ``path`` itself when nothing newer is there, also if it does not exist. A
    damaged file is chosen only when it is all there is.
    """
    path = Path(path)
    family = archive_family(path)
    candidates = [
        (version, 0, file)
        for version, file in family
        if version is not None and file.is_file()
    ]
    if any(not looks_broken(file) for _, file in family):
        candidates = [item for item in candidates if not looks_broken(item[2])]
        if not candidates and path.exists() and looks_broken(path):
            path = next(f for version, f in family if version is None)
    bare = next((file for version, file in family if version is None), None)
    if not candidates:
        return bare if bare is not None and not path.exists() else path
    if bare is not None and bare.is_file() and not looks_broken(bare):
        with SessionReadView(bare) as view:
            try:
                version = int(view.get("meta", "format_version", 1))
            except (TypeError, ValueError):
                version = 1
        candidates.append((version, 1, bare))
    readable = [item for item in candidates if item[0] <= FORMAT_VERSION]
    return max(readable or candidates)[2]


def _was_deleted(path: Path) -> bool:
    """Whether nothing is left of the session at ``path``, in a folder that is there."""
    return path.parent.is_dir() and not archive_family(path)


def _in_force(marker: Any, folder: Path) -> Any:
    """``marker`` of a session in ``folder``, or None when all that continues it was deleted."""
    targets = marker.get("targets") if isinstance(marker, Mapping) else None
    if not isinstance(targets, list) or not targets:
        return marker
    paths = [one.get("path") if isinstance(one, Mapping) else None for one in targets]
    if all(isinstance(path, str) and path for path in paths):
        if all(_was_deleted(noted_file(path, folder)) for path in paths):
            return None
    return marker


def _highest_file(path: Path) -> Path:
    """The file of the newest format this version reads, by the names alone."""
    known = [
        (version or 0, file)
        for version, file in archive_family(path)
        if (version or 0) <= FORMAT_VERSION
    ]
    return max(known, default=(0, path))[1]


@contextmanager
def _readable(path: Path) -> Iterator[None]:
    """Say in words that nothing can be read of the file at ``path``."""
    try:
        yield
    except Exception as exc:
        if not (is_damage(exc) or is_corruption(exc)):
            raise
        raise SessionNotResumableError(
            f"{path.name} is not a session file, or so damaged that KT cannot read it"
        ) from exc


def resolve_resume_path(
    path: str | Path, *, session_dir: str | Path | None = None
) -> Path:
    """Follow explicit merge successors without changing historical lookups.

    An unreadable, unfinished, or ambiguous successor never falls back to the
    retired file; one whose successor was deleted is a session of its own
    again. API callers supply their authorized session directory.
    """
    current = Path(path).expanduser()
    root = Path(session_dir).expanduser().resolve() if session_dir is not None else None
    seen: set[Path] = set()
    expected_identity: str | None = None
    required_agents: set[str] = set()
    for _ in range(64):
        if root is not None and not current.resolve().is_relative_to(root):
            raise SessionNotResumableError(
                "Resume successor is outside the session directory"
            )
        # A damaged file is mended before an older one is taken in its place.
        with _readable(current):
            for file in dict.fromkeys((_highest_file(current), current_file(current))):
                mend_if_broken(file, thorough=True)
            current = current_file(current)
        current = current.resolve()
        if root is not None and not current.is_relative_to(root):
            raise SessionNotResumableError(
                "Resume successor is outside the session directory"
            )
        if current in seen:
            raise SessionNotResumableError("Resume successor chain contains a cycle")
        seen.add(current)
        if not current.is_file():
            if len(seen) == 1:
                raise FileNotFoundError(f"Session is missing: {current}")
            raise SessionNotResumableError(f"Resume successor is missing: {current}")
        with _readable(current), SessionReadView(current) as view:
            if not view.has_rows("meta"):
                raise SessionNotResumableError(f"There is no session in {current.name}")
            meta = {
                key: view.get("meta", key)
                for key in (
                    "conversation_id",
                    SUCCESSOR_KEY,
                    "live_graph_manifest",
                    "agents",
                )
            }
        if expected_identity and meta.get("conversation_id") != expected_identity:
            raise SessionNotResumableError(
                "Resume successor conversation identity changed"
            )
        successor = _in_force(meta.get(SUCCESSOR_KEY), current.parent)
        if successor is None:
            manifest = meta.get("live_graph_manifest")
            agents = (
                {
                    item.get("name")
                    for item in manifest.get("creatures", [])
                    if isinstance(item, dict)
                }
                if isinstance(manifest, dict)
                else set(meta.get("agents") or [])
            )
            if required_agents - agents:
                raise SessionNotResumableError(
                    "This session was joined with another one, which was divided"
                    " since; open one of the sessions that came of it"
                )
            return current
        if not isinstance(successor, dict):
            raise SessionNotResumableError("Invalid resume successor metadata")
        if successor.get("state") != "ready":
            raise SessionNotResumableError(
                "Session retirement is pending a durable graph checkpoint"
            )
        targets = successor.get("targets")
        if (
            successor.get("kind") != "merge"
            or not isinstance(targets, list)
            or len(targets) != 1
        ):
            raise SessionNotResumableError(
                "This session was divided; open one of the sessions that came of it"
            )
        target = targets[0]
        if (
            not isinstance(target, dict)
            or not isinstance(target.get("path"), str)
            or not target["path"]
        ):
            raise SessionNotResumableError("Invalid resume successor path")
        identity = target.get("conversation_id")
        if not isinstance(identity, str) or not identity:
            raise SessionNotResumableError(
                "Invalid resume successor conversation identity"
            )
        names = successor.get("agents", [])
        if not isinstance(names, list) or any(
            not isinstance(name, str) for name in names
        ):
            raise SessionNotResumableError("Invalid resume successor agent namespaces")
        required_agents.update(names)
        expected_identity = identity
        current = noted_file(target["path"], current.parent)
    raise SessionNotResumableError("Resume successor chain is too long")


def reject_retired_writer(store: Any) -> None:
    """Revalidate retirement after acquiring a live resume's writer lock.

    A store whose successor was deleted is a session of its own from here on.
    """
    marker = store.meta.get(SUCCESSOR_KEY)
    if marker is None:
        return
    if _in_force(marker, Path(store.path).parent) is not None:
        raise SessionNotResumableError(
            "Session was superseded during resume; retry using its current successor"
        )
    store.meta.pop(SUCCESSOR_KEY, None)


def active_resume_graph(engine: Any, path: Path) -> str | None:
    """Find an already-adopted canonical file without rebuilding its agents."""
    for graph_id, store in engine._session_stores.items():
        if same_session(store.path, path) and graph_id in engine._topology.graphs:
            with SessionReadView(path) as view:
                identity = view.get("meta", "conversation_id")
            if store.meta.get("conversation_id") != identity:
                raise SessionNotResumableError(
                    "Already-running session conversation identity changed"
                )
            return graph_id
    return None
