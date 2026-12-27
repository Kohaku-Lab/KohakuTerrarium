"""The engine of the node process, its link to the host and the sessions it brings back."""

import asyncio
from pathlib import Path

from kohakuterrarium import __version__
from kohakuterrarium.hosting.ending import end_process_soon
from kohakuterrarium.hosting.loop_watchdog import LoopWatchdog
from kohakuterrarium.hosting.process_metrics import get_aggregator
from kohakuterrarium.laboratory import ClientConfig
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.loopback import (
    LOOPBACK,
    LoopbackTransport,
)
from kohakuterrarium.laboratory.delivery.shelf import HOST_SHELF, MessageShelf
from kohakuterrarium.machines.answers import StudioManageLink
from kohakuterrarium.machines.node.apart.order import (
    AFTER_CRASH,
    FRESH,
    NodeOrder,
)
from kohakuterrarium.machines.node.directory import ReportingNode
from kohakuterrarium.machines.node.parts import NodeParts
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.identity.drive_settings import settings as drive_settings
from kohakuterrarium.studio.manage.hosts import Hosts
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.process import know_peers, settings_of_all
from kohakuterrarium.studio.node.project_servers import follow_projects
from kohakuterrarium.studio.node.rights import limits_from
from kohakuterrarium.studio.node.sessions.known import about, describe
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.live.after_start import bring_back
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.node.registry import offer_later
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A pause in these tells the host that one creature keeps the process busy.
HEARTBEAT_SECONDS = 1.0
# A session that takes longer to come back does not hold up the others.
BRING_BACK_SECONDS = 60.0


def _engine(order: NodeOrder) -> Terrarium:
    rights = order.rights
    return follow_projects(
        Terrarium(
            session_dir=order.session_dir,
            data_dir=order.data_dir,
            host_resources=rights.host_resources,
            limits=limits_from(rights.folders),
            served=True,
            **drive_settings.resolve_drive_kwargs(),
        )
    )


async def _join(
    link: ReportingNode, client: ClientConnector, coming: asyncio.Task | None
) -> None:
    """Connect to the host, once the sessions of ``coming`` had time to come back."""
    if coming is not None:
        # Whoever looked at a session finds it again, and not a missing one.
        await asyncio.wait({coming}, timeout=BRING_BACK_SECONDS)
    await client.start()
    await link.reporter.report()
    link.reporter.start()


async def run_node(order: NodeOrder, ends: asyncio.Event) -> None:
    """Run the creatures of one account until ``ends`` is set."""
    get_aggregator()
    register_group_hooks()
    operations.load()
    offer_later("kohakuterrarium.api.ext.beside", streams=["package.page"])
    watchdog = LoopWatchdog()
    watchdog.start()
    engine = _engine(order)
    engine._runtime_prompt.attach()
    client = ClientConnector(
        ClientConfig(
            client_name=HOST_NODE_ID,
            host_url=f"{LOOPBACK}:{order.port}",
            token=order.token,
            heartbeat_interval_seconds=HEARTBEAT_SECONDS,
            reconnect_initial_delay_seconds=0.1,
            reconnect_max_delay_seconds=1.0,
        ),
        LoopbackTransport(),
        framework_version=__version__,
    )
    link = ReportingNode(client, engine, describe, about)
    parts = NodeParts(engine, link)
    managers = StudioManageLink(engine, link)
    know_peers(engine, order.has_peers)
    shelf = MessageShelf(Path(order.session_dir) / HOST_SHELF)
    coming: asyncio.Task | None = None
    joining: asyncio.Task | None = None
    ending: asyncio.Task | None = None
    link.reporter.stirring.follow(settings_of_all(engine))
    try:
        # What waits goes before anything a creature says once it is back.
        parts.keep_on(shelf)
        if order.brings_back:
            # After a crash nobody knows whether the same turn would end it again.
            coming = bring_back(
                LocalTerrariumService(engine),
                left_out=order.left_out,
                nudge=order.why != AFTER_CRASH,
            )
        joining = asyncio.create_task(
            _join(link, client, None if order.why == FRESH else coming)
        )
        ending = asyncio.create_task(ends.wait())
        await asyncio.wait({joining, ending}, return_when=asyncio.FIRST_COMPLETED)
        if joining.done():
            joining.result()
        await ending
    finally:
        logger.info("node process ends")
        for task in (joining, ending):
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        await Hosts.stop_all(engine)
        await link.reporter.stop()
        if coming is not None:
            coming.cancel()
            await asyncio.gather(coming, return_exceptions=True)
        await parts.end_streams()
        await client.stop()
        parts.close()
        managers.detach()
        shelf.close()
        await engine.shutdown()
        close_session_index()
        watchdog.stop()
        end_process_soon()


__all__ = ["run_node"]
