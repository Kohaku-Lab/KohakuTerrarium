"""Build the node of this computer that one account, or the whole server, works in."""

from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium import __version__
from kohakuterrarium.api.restore_setting import auto_resume_enabled
from kohakuterrarium.laboratory.node.apart.node import ApartNode
from kohakuterrarium.laboratory.node.apart.order import NodeOrder, Rights
from kohakuterrarium.laboratory.node.host import HostNode
from kohakuterrarium.laboratory.node.settings import runs_separate
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.sessions.known import keep_facts
from kohakuterrarium.studio.sessions.live.after_start import at_work
from kohakuterrarium.studio.sessions.deleting import refuse_deleted
from kohakuterrarium.studio.sessions.registry import get_session_meta
from kohakuterrarium.studio.sessions.rejoined import learn_sessions, stop_returned
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_level_name

operations.load()


def make_node(
    session_dir: str | Path,
    *,
    data_dir: str | None = None,
    host_resources: bool = True,
    limits: Limits | None = None,
    **engine: Any,
) -> HostNode:
    """A node that saves its sessions in ``session_dir``.

    Its creatures run in this process or in one of their own, as the settings say.
    ``engine`` configures an engine in this process; another process reads the
    settings for that itself.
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
            at_work=partial(at_work, session_dir),
            version=__version__,
            on_join=learn_sessions,
        )
        keep_facts(node.service)
    else:
        register_group_hooks()
        node = HostNode(
            Terrarium(
                session_dir=str(session_dir),
                data_dir=data_dir,
                host_resources=host_resources,
                limits=limits,
                served=True,
                **engine,
            ),
            session_dir,
            version=__version__,
            on_join=learn_sessions,
        )
    refuse_deleted(node.service)
    node.service.group.learn = partial(learn_sessions, node.service)
    node.service.group.stop_session = partial(stop_returned, node.service)
    # The metadata is found through the service, which the Terrarium cannot import.
    node.service.set_runtime_graph_meta_lookup(partial(get_session_meta, node.service))
    return node


__all__ = ["make_node"]
