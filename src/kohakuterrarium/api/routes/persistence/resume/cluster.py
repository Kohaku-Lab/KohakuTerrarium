"""Cluster-member validation, persistence lookup, and remote adoption."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.api.routes.persistence.resume.artifacts import bringing_pictures
from kohakuterrarium.api.routes.persistence.resume.cluster_compensation import (
    record_before,
    rollback_cluster_resume,
    snapshot_controller_state,
)
from kohakuterrarium.api.routes.persistence.resume.here import (
    check_here,
    resume_here,
)
from kohakuterrarium.api.routes.persistence.resume.limits import (
    HOST_NODE,
    ResumeFolders,
    limit_resume,
)
from kohakuterrarium.api.routes.persistence.resume.missed import resuming
from kohakuterrarium.api.routes.persistence.resume.remote import (
    RemoteMirrorSnapshot,
    snapshot_mirror,
)
from kohakuterrarium.errors import error_text
from kohakuterrarium.session.machines.holder import REMOVED_KEY, TEAM_KEY
from kohakuterrarium.session.machines.unanswered import cut_short
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.models import saved_models
from kohakuterrarium.studio.node.sessions.here import paths_here
from kohakuterrarium.studio.persistence.resume.rest import wait_for_the_rest
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.cluster.fold import home_member
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.left_out import known_there
from kohakuterrarium.studio.sessions.lifecycle import now_iso, register_session_meta
from kohakuterrarium.terrarium.multi_node.away.returns import Place
from kohakuterrarium.terrarium.multi_node.claims import IdClaim, choose_for_saved
from kohakuterrarium.terrarium.multi_node.cluster import session_scope
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts
from kohakuterrarium.terrarium.multi_node.group.settle import join_channels
from kohakuterrarium.terrarium.multi_node.record import goes_on_at, resumed_on
from kohakuterrarium.terrarium.multi_node.routing import graph_members
from kohakuterrarium.terrarium.multi_node.taking import bind_home
from kohakuterrarium.terrarium.service.node.unanswered import text_of
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_CORRUPT = "corrupt_cluster_members"

# What an entry of a saved team calls its session by.
_NAMES = ("sid", "file")


class ClusterMember(BaseModel):
    """One member of a cluster session.

    ``file`` is the name its file is saved under, empty where that is ``sid``.
    """

    sid: str
    on_node: str
    file: str = ""


def validate_cluster_member_selection(
    requested: list[ClusterMember] | None,
    saved: list[ClusterMember] | None,
    *,
    primary_sid: str,
    primary_on_node: str | None,
) -> None:
    """Validate persisted membership and the selected primary before mutation."""
    selected = requested or saved
    if requested is not None and saved is not None:
        requested_ids = [member.sid for member in requested]
        saved_ids = [member.sid for member in saved]
        if len(requested_ids) != len(saved_ids) or set(requested_ids) != set(saved_ids):
            raise HTTPException(
                status_code=400,
                detail=(
                    "cluster resume members must include every persisted "
                    "cluster member exactly once"
                ),
            )
    if not selected:
        return
    member_ids = [member.sid for member in selected]
    if len(member_ids) != len(set(member_ids)):
        raise HTTPException(
            status_code=400,
            detail="cluster resume members must use unique session ids",
        )
    if len(selected) < 2:
        return
    primary_matches = [member for member in selected if member.sid == primary_sid]
    if len(primary_matches) != 1:
        raise HTTPException(
            status_code=400,
            detail="cluster resume members must contain the requested primary session",
        )
    if primary_on_node is not None and primary_matches[0].on_node != primary_on_node:
        raise HTTPException(
            status_code=400,
            detail="cluster primary worker does not match on_node",
        )


def workers_of(service: Any) -> tuple[str, ...]:
    """The connected workers of a service, none without one."""
    return getattr(service, "connected_nodes", tuple)()


def members_to_resume(
    requested: list[ClusterMember] | None,
    saved: list[ClusterMember] | None,
    *,
    primary_sid: str,
    on_node: str | None,
) -> list[ClusterMember] | None:
    """The team to resume; ``None`` when the session resumes alone.

    ``on_node`` is the machine the user chose. A session that is brought to another
    one than it ran on comes back without its saved team.
    """
    if requested or not saved:
        return requested
    home = home_of(saved, primary_sid)
    return saved if on_node in (None, home) else None


def graph_of(member: ClusterMember) -> str:
    """The graph a member runs as: its file is called after that."""
    return member.file or member.sid


def place_of(member: ClusterMember) -> Place:
    """The machine of a member and the graph it runs as."""
    return member.on_node, graph_of(member)


def home_of(members: list[ClusterMember] | None, sid: str) -> str | None:
    """The machine of one member, ``None`` for a session outside of a team."""
    return next((one.on_node for one in members or () if one.sid == sid), None)


def with_saved_files(
    requested: list[ClusterMember] | None, saved: list[ClusterMember] | None
) -> list[ClusterMember] | None:
    """The requested members with the file names the saved membership gives them."""
    names = {one.sid: one.file for one in saved or ()}
    if requested is None:
        return None
    return [
        member.model_copy(update={"file": names.get(member.sid, member.file)})
        for member in requested
    ]


def without_deleted(
    requested: list[ClusterMember] | None,
    saved: list[ClusterMember] | None,
    *,
    primary_sid: str,
    find: Callable[[str], Path | None],
) -> tuple[list[ClusterMember] | None, list[ClusterMember] | None]:
    """Leave out the members of a saved team that were deleted or have left it.

    Reads the files that ``find`` names. A team of which only the primary one is left is none.
    """
    team = {name for one in saved or () for name in (one.sid, one.file) if name}
    gone = {
        one.sid
        for one in saved or ()
        if one.sid != primary_sid
        and not _is_member(find(one.file or one.sid), one, team)
    }
    if not gone:
        return requested, saved
    logger.warning(
        "Members that were deleted or left the team are left out", sessions=sorted(gone)
    )
    left = [
        [one for one in members or () if one.sid not in gone]
        for members in (requested, saved)
    ]
    requested, saved = (one if len(one) > 1 else None for one in left)
    return requested, saved


def _is_member(path: Path | None, member: ClusterMember, team: set[str]) -> bool:
    """Whether a member has a file, and it does not say that it left the ``team`` or was
    removed from it."""
    if path is None:
        return False
    try:
        meta = read_session_meta(path, keys=(TEAM_KEY, REMOVED_KEY))
    except Exception:  # noqa: BLE001 - its own resume says what is wrong with it
        return True
    if meta.get(REMOVED_KEY):
        return False
    if not isinstance(raw := meta.get(TEAM_KEY), list):
        return True
    named = {one.get(key) for one in raw if isinstance(one, dict) for key in _NAMES}
    return bool(named & (team - {member.sid, member.file}))


def read_saved_cluster_members(path: Path) -> list[ClusterMember] | None:
    """Read valid persisted cluster membership from a saved store.

    An absent field returns ``None`` for a single-session resume, and so does a session
    that was removed from the team it names. Present but
    unreadable or malformed membership fails closed before any runtime mutation.
    The blocking store access must run through :func:`asyncio.to_thread`.
    """
    if not path.exists():
        return None
    try:
        meta = read_session_meta(path)
    except Exception as exc:
        raise _corrupt_cluster_members(
            f"Unable to read persisted cluster membership: {error_text(exc)}"
        ) from exc
    if not isinstance(meta, dict):
        raise _corrupt_cluster_members("Persisted session metadata is not an object")
    raw = meta.get(TEAM_KEY, [])
    if raw == [] or meta.get(REMOVED_KEY):
        return None
    if not isinstance(raw, list) or len(raw) < 2:
        raise _corrupt_cluster_members(
            "Persisted cluster_members must contain at least two members"
        )
    members: list[ClusterMember] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise _corrupt_cluster_members(
                f"Persisted cluster member at index {index} is not an object"
            )
        sid = entry.get("sid")
        node = entry.get("on_node")
        if not (isinstance(sid, str) and sid and isinstance(node, str) and node):
            raise _corrupt_cluster_members(
                f"Persisted cluster member at index {index} requires sid and on_node"
            )
        file = entry.get("file")
        members.append(
            ClusterMember(
                sid=sid, on_node=node, file=file if isinstance(file, str) else ""
            )
        )
    return _saved_members(path, members)


def _saved_members(path: Path, members: list[ClusterMember]) -> list[ClusterMember]:
    """The members by saved session, also where the file names their live graphs.

    A live graph's mirror carries the id of the session it was resumed from.
    """
    own_id = read_saved_session_id(path)
    if not own_id or own_id in {member.sid for member in members}:
        return members
    saved = [
        member.model_copy(
            update={
                "sid": read_saved_session_id(path.with_name(f"{member.sid}.kohakutr"))
                or member.sid
            }
        )
        for member in members
    ]
    return saved if own_id in {member.sid for member in saved} else members


def _corrupt_cluster_members(message: str) -> HTTPException:
    return HTTPException(
        status_code=422,
        detail={"code": _CORRUPT, "message": message},
    )


def is_unreadable(exc: HTTPException) -> bool:
    """Whether a saved session could not be read, which one being deleted cannot either."""
    return isinstance(exc.detail, dict) and exc.detail.get("code") == _CORRUPT


def read_saved_session_id(path: Path) -> str:
    """Return the persisted graph identity even when its file was renamed."""
    if not path.exists():
        return ""
    try:
        return str(read_session_meta(path).get("session_id") or "")
    except Exception:
        return ""


async def _stay_apart(
    service: Any, one: tuple[str, dict, str], other: tuple[str, dict, str]
) -> bool:
    """Whether two resumed members are sessions of one machine with a channel each of
    the same name: only a member on another machine joins them.
    """
    (one_id, _, node), (other_id, _, other_node) = one, other
    if node != other_node or getattr(service, "group", None) is None:
        return False
    names = {one_id: set(), other_id: set()}
    for part in await gather_parts(service, names):
        names[part["graph_id"]] |= {channel["name"] for channel in part["channels"]}
    return bool(names[one_id] & names[other_id])


async def resume_cluster(
    service: TerrariumService,
    claim: IdClaim,
    request: Request,
    host,
    members: list[ClusterMember],
    primary_on_node: str,
    session_name: str,
    *,
    primary_sid: str,
    session_dir: Path,
    pwd_override: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    member_workspace_overrides: dict[str, dict[str, str]] | None = None,
    member_pwd_overrides: dict[str, str] | None = None,
    member_image_repair_confirmations: dict[str, str] | None = None,
    work: WorkFolders,
    resolve_session_path: Callable[[str, Path], Path | None],
    worker_workspace_preflight: Callable[..., Awaitable[dict[str, Any]]],
    push_and_resume_member: Callable[..., Awaitable[tuple]],
    persist_remote_workspace_meta: Callable[..., Any],
    partial_dirty: Callable[[BaseException, list], HTTPException],
    remote_mirror_rollback_error: type[BaseException],
    running: Mapping[str, tuple[str, str]] = MappingProxyType({}),
) -> dict:
    """Resume all cluster members on their workers and restore their links.

    A member in ``running`` runs already, as that session on that node: it stays as
    it is and the others join it.

    Store paths and worker connectivity are validated before mutation. The
    refreshed roster supplies authoritative creature IDs for routing and
    relinking, while the response represents the primary member.
    """
    member_ids = [member.sid for member in members]
    if len(set(member_ids)) != len(member_ids):
        raise HTTPException(
            status_code=400,
            detail="cluster resume members must use unique session ids",
        )
    primary_matches = [member for member in members if member.sid == primary_sid]
    if len(primary_matches) != 1:
        raise HTTPException(
            status_code=400,
            detail="cluster resume members must contain the requested primary session",
        )
    primary_member = primary_matches[0]
    if primary_member.on_node != primary_on_node:
        raise HTTPException(
            status_code=400,
            detail="cluster primary worker does not match on_node",
        )

    paths: dict[str, Path] = {}
    for member in members:
        resolved = await asyncio.to_thread(
            resolve_session_path, member.file or member.sid, session_dir
        )
        if resolved is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "CF-6 cluster resume: no saved store for member "
                    f"sid={member.sid!r}"
                ),
            )
        paths[member.sid] = resolved

    ordered: list[ClusterMember] = [primary_member] + [
        member for member in members if member.sid != primary_member.sid
    ]
    if workspace_overrides and len(ordered) > 1:
        raise HTTPException(
            status_code=422,
            detail="Cluster workspace overrides must be scoped by member session ID",
        )
    known_member_ids = set(member_ids)
    unknown_override_ids = (
        set(member_workspace_overrides or {})
        | set(member_pwd_overrides or {})
        | set(member_image_repair_confirmations or {})
    ) - known_member_ids
    if unknown_override_ids:
        raise HTTPException(
            status_code=422,
            detail=(
                "Cluster workspace overrides reference unknown member sessions: "
                f"{sorted(unknown_override_ids)!r}"
            ),
        )
    member_overrides: dict[str, dict[str, str] | None] = {}
    member_pwds: dict[str, str | None] = {}
    for member in ordered:
        replacements = (member_workspace_overrides or {}).get(member.sid)
        if len(ordered) == 1 and replacements is None:
            replacements = workspace_overrides
        member_overrides[member.sid] = replacements
        member_pwd = (member_pwd_overrides or {}).get(member.sid)
        member_pwds[member.sid] = member_pwd if member_pwd is not None else pwd_override

    folders: dict[str, ResumeFolders] = {}
    for member in ordered:
        with resuming(member):
            if member.sid in running:
                continue
            await wait_for_the_rest(service, paths[member.sid])
            chosen = folders[member.sid] = await limit_resume(
                work,
                paths[member.sid],
                service=service,
                node=member.on_node,
                pwd=member_pwds[member.sid],
                overrides=member_overrides[member.sid],
            )
            if member.on_node == HOST_NODE:
                await check_here(paths[member.sid], chosen)
                continue
            await worker_workspace_preflight(
                host,
                paths[member.sid],
                member.on_node,
                replacements=chosen.overrides,
                pwd_override=chosen.pwd,
                closed_members=chosen.closed,
            )

    resumed: dict[str, tuple[str, dict, str]] = {}
    remote_paths: dict[str, str] = {}
    worker_creatures_by_member: dict[str, list[dict[str, Any]]] = {}
    registered_session_ids: list[str] = []
    connected_pairs: list[tuple[str, str]] = []
    mirror_snapshots: list[Any] = []
    saved_before: list[RemoteMirrorSnapshot] = []
    controller_snapshots = []
    resumed_ids: set[str] = set()
    known: dict[str, dict[str, int] | None] = {}
    records = {one.sid: record_before(service, paths[one.sid]) for one in ordered}

    def started() -> dict[str, tuple[str, dict, str]]:
        """What to stop again on a failure: not what ran before."""
        return {sid: one for sid, one in resumed.items() if sid not in running}

    try:
        for member in ordered:
            with resuming(member):
                if member.sid in running:
                    graph_id, node = running[member.sid]
                    meta = await asyncio.to_thread(read_session_meta, paths[member.sid])
                    resumed[member.sid] = (graph_id, meta, node)
                    resumed_ids |= graph_members(service, graph_id)
                    continue
                if member.on_node == HOST_NODE:
                    claim.resumes.add(normalize_session_stem(paths[member.sid]))
                    before = await asyncio.to_thread(snapshot_mirror, paths[member.sid])
                    session = await resume_here(
                        service,
                        request,
                        paths[member.sid],
                        folders[member.sid],
                        work=work,
                        image_repair_confirmation=(
                            member_image_repair_confirmations or {}
                        ).get(member.sid),
                        member_id=member.sid,
                    )
                    saved_here = paths_here(service)[session.session_id]
                    resumed[member.sid] = (
                        session.session_id,
                        await asyncio.to_thread(read_session_meta, saved_here),
                        HOST_NODE,
                    )
                    saved_before.append(before)
                    worker_creatures_by_member[member.sid] = session.creatures
                    resumed_ids.update(c["creature_id"] for c in session.creatures)
                    continue
                choose = await asyncio.to_thread(choose_for_saved, paths[member.sid])
                models = await asyncio.to_thread(saved_models, paths[member.sid])
                cut = await asyncio.to_thread(
                    cut_short, paths[member.sid], member.on_node, workers_of(service)
                )
                (
                    new_sid,
                    new_meta,
                    _member_pwd_exists,
                    remote_session_path,
                    worker_creatures,
                ) = await push_and_resume_member(
                    host=host,
                    request=request,
                    path=paths[member.sid],
                    on_node=member.on_node,
                    pwd_override=folders[member.sid].pwd,
                    workspace_overrides=folders[member.sid].overrides,
                    closed_members=folders[member.sid].closed,
                    image_repair_confirmation=(
                        member_image_repair_confirmations or {}
                    ).get(member.sid),
                    member_id=member.sid,
                    taken_ids=resumed_ids
                    | await claim.take(
                        member.on_node,
                        choose,
                        resumes=normalize_session_stem(paths[member.sid]),
                    ),
                    models=models,
                    mirror=service.mirror,
                    cut=cut,
                    goes_on=goes_on_at(service, graph_of(member), member.on_node),
                    known_parts=await known_there(service, paths[member.sid]),
                    bring=bringing_pictures(
                        service, service.mirror, work, paths[member.sid], member.on_node
                    ),
                    counted=partial(known.__setitem__, member.sid),
                )
                resumed_ids.update(
                    str(item["creature_id"])
                    for item in worker_creatures
                    if item.get("creature_id")
                )
                resumed[member.sid] = (new_sid, new_meta, member.on_node)
                remote_paths[member.sid] = remote_session_path
                worker_creatures_by_member[member.sid] = worker_creatures
        new_session_ids = [new_sid for new_sid, _meta, _node in resumed.values()]
        if len(set(new_session_ids)) != len(new_session_ids):
            raise RuntimeError("workers returned duplicate resumed session ids")
        for member in ordered:
            _new_sid, new_meta, node = resumed[member.sid]
            if member.sid in running or node == HOST_NODE:
                continue
            snapshot = await asyncio.to_thread(
                persist_remote_workspace_meta,
                paths[member.sid],
                new_meta,
                node,
                ends=known.get(member.sid),
            )
            mirror_snapshots.append(snapshot)
    except BaseException as exc:
        rollback_errors = await rollback_cluster_resume(
            service,
            started(),
            registered_session_ids,
            connected_pairs,
            mirror_snapshots,
            controller_snapshots,
            saved_before,
            records,
        )
        if isinstance(exc, asyncio.CancelledError):
            raise
        if rollback_errors or isinstance(exc, remote_mirror_rollback_error):
            raise partial_dirty(exc, rollback_errors) from exc
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=502, detail=f"cluster member resume failed: {text_of(exc)}"
        ) from exc

    new_creature_ids_by_member: dict[str, list[str]] = {
        member_id: [
            str(creature["creature_id"])
            for creature in creatures
            if creature.get("creature_id")
        ]
        for member_id, creatures in worker_creatures_by_member.items()
    }
    for original_sid, (_new_sid, member_meta, _node) in resumed.items():
        if not new_creature_ids_by_member.get(original_sid):
            new_creature_ids_by_member[original_sid] = [
                str(agent) for agent in (member_meta.get("agents") or []) if agent
            ]
    controller_snapshots.extend(
        snapshot_controller_state(
            service,
            resumed[member.sid][0],
            new_creature_ids_by_member.get(member.sid, []),
        )
        for member in ordered
        if member.sid not in running
    )
    for original_sid, (new_sid, _meta, node) in started().items():
        if node == HOST_NODE:
            continue
        resumed_on(service, new_sid, node, known.get(original_sid))
    list_creatures = getattr(service, "list_creatures", None)
    roster: tuple = ()
    if callable(list_creatures):
        try:
            nodes = {node for _sid, _meta, node in resumed.values()}
            roster = tuple(await list_creatures(nodes=nodes))
        except asyncio.CancelledError:
            await rollback_cluster_resume(
                service,
                started(),
                registered_session_ids,
                connected_pairs,
                mirror_snapshots,
                controller_snapshots,
                saved_before,
                records,
            )
            raise
        except Exception:  # pragma: no cover - defensive
            roster = ()
    for original_sid, (new_sid, _meta, _node) in resumed.items():
        creature_ids: list[str] = []
        for creature in roster:
            if getattr(creature, "graph_id", None) == new_sid:
                creature_ids.append(str(creature.creature_id))
        if creature_ids:
            new_creature_ids_by_member[original_sid] = creature_ids
    names = {str(c.creature_id): c.name for c in roster}

    try:
        for original_sid, (new_sid, new_meta, node) in started().items():
            if node == HOST_NODE:
                continue
            creature_ids = new_creature_ids_by_member.get(original_sid, [])
            creature_id = (
                creature_ids[0] if creature_ids else (new_meta.get("agents") or [""])[0]
            )
            published_creature_ids = creature_ids or (
                [str(creature_id)] if creature_id else []
            )
            for cid in published_creature_ids:
                bind_home(service, cid, node)
            register_session_meta(
                service,
                new_sid,
                {
                    "name": name_in_meta(
                        new_meta,
                        original_sid,
                        creatures=worker_creatures_by_member.get(original_sid, []),
                    ),
                    "config_path": new_meta.get("config_path", ""),
                    "pwd": new_meta.get("pwd", ""),
                    "created_at": new_meta.get("created_at"),
                    "on_node": node,
                    "resumed_from": str(paths[original_sid]),
                    "remote_session_path": remote_paths[original_sid],
                    "conversation_id": str(new_meta.get("conversation_id") or ""),
                    "creature_id": creature_id,
                    "creature_name": names.get(str(creature_id), ""),
                    "creature_ids": published_creature_ids,
                },
            )
            registered_session_ids.append(new_sid)
    except BaseException as exc:
        rollback_errors = await rollback_cluster_resume(
            service,
            started(),
            registered_session_ids,
            connected_pairs,
            mirror_snapshots,
            controller_snapshots,
            saved_before,
            records,
        )
        if isinstance(exc, asyncio.CancelledError):
            raise
        if rollback_errors:
            raise partial_dirty(exc, rollback_errors) from exc
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=502, detail=f"cluster registration failed: {text_of(exc)}"
        ) from exc

    primary_creature_ids = new_creature_ids_by_member.get(primary_member.sid, [])
    primary_cid = primary_creature_ids[0] if primary_creature_ids else None
    try:
        if not primary_cid:
            raise RuntimeError("resumed primary creature is missing from the roster")
        if getattr(service, "group", None) is not None:
            await join_channels(service, [one[0] for one in resumed.values()])
        for member in ordered[1:]:
            peer_creature_ids = new_creature_ids_by_member.get(member.sid, [])
            peer_cid = peer_creature_ids[0] if peer_creature_ids else None
            if not peer_cid:
                raise RuntimeError(
                    f"resumed member {member.sid!r} is missing from the roster"
                )
            # Members that a creator or a shared channel joins need no other one, and
            # one that ran on is where the team left it.
            team = session_scope(service, resumed[primary_member.sid][0])
            if member.sid in running or resumed[member.sid][0] in team:
                continue
            if await _stay_apart(
                service, resumed[primary_member.sid], resumed[member.sid]
            ):
                continue
            connected_pairs.append((primary_cid, peer_cid))
            await service.connect(
                primary_cid, peer_cid, channel="default", into=primary_cid
            )
    except BaseException as exc:
        rollback_errors = await rollback_cluster_resume(
            service,
            started(),
            registered_session_ids,
            connected_pairs,
            mirror_snapshots,
            controller_snapshots,
            saved_before,
            records,
        )
        if isinstance(exc, asyncio.CancelledError):
            raise
        if rollback_errors:
            raise partial_dirty(exc, rollback_errors) from exc
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=502, detail=f"cluster relink failed: {text_of(exc)}"
        ) from exc

    names_of_teams = getattr(service, "team_names", None)
    if running and names_of_teams is not None:
        # The part that ran on may have got another name meanwhile.
        await names_of_teams.came_back([one[0] for one in started().values()])

    primary_new_sid, primary_meta, _ = resumed[primary_member.sid]
    home_sid = home_member(service, primary_new_sid)
    home_meta, home_node = next(
        ((meta, node) for sid, meta, node in resumed.values() if sid == home_sid),
        (primary_meta, primary_member.on_node),
    )
    name = name_in_meta(
        primary_meta,
        session_name,
        creatures=worker_creatures_by_member.get(primary_member.sid, []),
    )
    creatures_payload: list[dict] = [
        {**creature, "home_node": primary_member.on_node}
        for creature in worker_creatures_by_member.get(primary_member.sid, [])
    ]
    refreshed_primary_creatures: list[dict] = []
    for creature in roster:
        if getattr(creature, "graph_id", None) != primary_new_sid:
            continue
        refreshed_primary_creatures.append(
            {
                "creature_id": creature.creature_id,
                "name": creature.name,
                "home_node": primary_member.on_node,
                "running": getattr(creature, "is_running", True),
                "is_privileged": getattr(creature, "is_privileged", False),
            }
        )
    if refreshed_primary_creatures:
        creatures_payload = refreshed_primary_creatures
    if not creatures_payload:
        creatures_payload = [
            {"creature_id": agent, "name": agent}
            for agent in (primary_meta.get("agents") or [])
        ]
    synthetic = Session(
        session_id=primary_new_sid,
        name=name,
        creatures=creatures_payload,
        channels=[],
        has_root=bool(home_meta.get("terrarium_creatures")),
        pwd=home_meta.get("pwd", ""),
        created_at=now_iso(),
        config_path=home_meta.get("config_path", ""),
        home_node=home_node,
    )
    instance_type = (
        "terrarium" if home_meta.get("config_type") == "terrarium" else "agent"
    )
    return {
        "instance_id": primary_new_sid,
        "type": instance_type,
        "session_name": name,
        "session": asdict(synthetic),
        "on_node": home_node,
        "cluster_members": [
            {"sid": new_sid, "on_node": node}
            for new_sid, _meta, node in resumed.values()
        ],
    }
