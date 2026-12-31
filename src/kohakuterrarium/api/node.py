"""Build the node of this computer that one account, or the whole server, works in."""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.session.run_state as run_state
from kohakuterrarium import __version__
from kohakuterrarium.api.routes.persistence.resume.absent import (
    bring_members_back,
    bring_sessions_back,
    keep_trying,
    know_folders,
)
from kohakuterrarium.api.caller.work_folders import WorkFolders, every_folder
from kohakuterrarium.machines.node.apart.node import ApartNode
from kohakuterrarium.machines.node.apart.order import NodeOrder, Rights
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.studio.identity.node_settings import runs_separate
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.manage.afar.host import ManagedAfar
from kohakuterrarium.studio.manage.hosts import Hosts
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.project_servers import follow_projects
from kohakuterrarium.studio.node.sessions.known import keep_facts
from kohakuterrarium.studio.persistence.projects.store import projects_in
from kohakuterrarium.studio.persistence.session_index.late_talk import (
    TURN_OVER,
    late_talk,
)
from kohakuterrarium.studio.sessions.cluster.host_settings import SettingsForAll
from kohakuterrarium.studio.sessions.cluster.known_machines import KnownMachines
from kohakuterrarium.studio.sessions.cluster.saved_teams import SavedTeams
from kohakuterrarium.studio.sessions.cluster.team_names import TeamNames
from kohakuterrarium.studio.sessions.live.after_start import crashed
from kohakuterrarium.studio.sessions.deleting import refuse_deleted
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.studio.sessions.parts import PartKeeper
from kohakuterrarium.studio.sessions.registry import get_session_meta
from kohakuterrarium.studio.sessions.rejoined import (
    keep_deleting,
    learn_sessions,
    stop_returned,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.budding.copies import PLACE, sweep_soon
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_level_name

open_saved = deferred(
    "kohakuterrarium.api.routes.persistence.resume.managers:open_saved"
)
bring_for_manager = deferred(
    "kohakuterrarium.api.routes.catalog.bring:bring_for_manager"
)
was_doing = deferred("kohakuterrarium.studio.node.ended:was_doing")

operations.load()


async def take_in(service: MultiNodeTerrariumService, node_id: str) -> None:
    """Learn what a worker that joined runs, and resume what ended with its process."""
    await service.host_settings.tell(node_id)
    await learn_sessions(service, node_id)
    if not auto_resume_enabled():
        record_of(service).returns.cut_off.clear()
    await bring_members_back(service, node_id)
    await bring_sessions_back(service, node_id)
    if (managers := service.group.managers) is not None:
        managers.is_back(node_id)


async def while_there(service: MultiNodeTerrariumService, node_id: str) -> None:
    """What is done for a worker for as long as it is connected."""
    await asyncio.gather(
        keep_trying(service, node_id),
        keep_deleting(service, node_id),
        service.host_settings.follow(node_id),
    )


def make_node(
    session_dir: str | Path,
    *,
    data_dir: str | None = None,
    host_resources: bool = True,
    limits: Limits | None = None,
    folders: Callable[[], WorkFolders] = every_folder,
    **engine: Any,
) -> HostNode:
    """A node that saves its sessions in ``session_dir``.

    Its creatures run in this process or in one of their own, as the settings say.
    ``folders`` tells where sessions work that come back to their team by themselves.
    ``engine`` configures an engine in this process; another process reads the
    settings for that itself. Copies of projects that buds left behind are tidied a while
    afterwards.
    """
    if runs_separate():
        node: HostNode = ApartNode(
            session_dir,
            NodeOrder(
                session_dir=str(session_dir),
                data_dir=data_dir,
                rights=Rights.of(host_resources, limits),
                server_key=run_state.SERVER_KEY,
                brings_back=auto_resume_enabled(),
                log_level=get_level_name(),
            ),
            at_work=partial(crashed, session_dir),
            was_doing=partial(was_doing, session_dir),
            version=__version__,
            on_join=take_in,
            while_there=while_there,
        )
        keep_facts(node.service)
    else:
        register_group_hooks()
        node = HostNode(
            follow_projects(
                Terrarium(
                    session_dir=str(session_dir),
                    data_dir=data_dir,
                    host_resources=host_resources,
                    limits=limits,
                    served=True,
                    **engine,
                )
            ),
            session_dir,
            version=__version__,
            on_join=take_in,
            while_there=while_there,
            before_end=Hosts.stop_all,
        )
    account = asking.account_file(session_dir)
    node.service.host_settings = SettingsForAll(
        node.service,
        lambda: asking.host_file() if node.acts_for_host else account,
        projects_in(data_dir),
    )
    refuse_deleted(node.service)
    sweep_soon(Path(data_dir or config_dir()) / PLACE, [Path(session_dir)])
    machines = KnownMachines(node.service, Path(session_dir))
    machines.expect()
    node.service.saved_teams = SavedTeams(node.service, machines)
    node.service.team_names = TeamNames(node.service)
    know_folders(node.service, folders)
    node.parts = PartKeeper(node.service, node.mirror)
    node.service.group.learn = partial(learn_sessions, node.service)
    node.service.group.stop_session = partial(stop_returned, node.service)
    managed = ManagedAfar(node.service, open_saved, bring_for_manager)
    node.service.group.managers = managed
    node.managers.answer = managed.answer

    def heard(session_id: str, event_type: str) -> None:
        managed.happened(session_id, event_type)
        if event_type in TURN_OVER:
            late_talk.soon(node.mirror.path_of(session_id))

    node.mirror.on_event = heard
    # The metadata is found through the service, which the Terrarium cannot import.
    node.service.set_runtime_graph_meta_lookup(partial(get_session_meta, node.service))
    return node


__all__ = ["make_node"]
