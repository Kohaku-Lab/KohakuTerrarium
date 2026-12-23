"""Build the node of this computer that one account, or the whole server, works in."""

from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium import __version__
from kohakuterrarium.laboratory.node.host import HostNode
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.sessions.deleting import refuse_deleted
from kohakuterrarium.studio.sessions.registry import get_session_meta
from kohakuterrarium.studio.sessions.rejoined import learn_sessions
from kohakuterrarium.terrarium import Terrarium

operations.load()


def make_node(session_dir: str | Path, **engine: Any) -> HostNode:
    """A node that saves its sessions in ``session_dir``; ``engine`` configures it."""
    register_group_hooks()
    node = HostNode(
        Terrarium(session_dir=str(session_dir), **engine),
        session_dir,
        version=__version__,
        on_join=learn_sessions,
    )
    refuse_deleted(node.service)
    node.service.group.learn = partial(learn_sessions, node.service)
    # The metadata is found through the service, which the Terrarium cannot import.
    node.service.set_runtime_graph_meta_lookup(partial(get_session_meta, node.service))
    return node


__all__ = ["make_node"]
